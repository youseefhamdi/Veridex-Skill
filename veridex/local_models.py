"""Optional offline ONNX adapters. Inputs are trusted model directories, never manuscript paths."""
from pathlib import Path
import json


class Encoder:
    def __init__(self, root, mode, device):
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise ValueError("Install numpy, tokenizers and onnxruntime for local models") from exc
        self.np = np
        root = Path(root)
        cfg = json.loads((root/"config.json").read_text())
        self.mode = mode
        self.labels = {str(v).lower():int(k) for k,v in cfg.get("id2label",{}).items()}
        if mode=="nli" and set(self.labels)!={"contradiction","neutral","entailment"}:
            raise ValueError("Expected explicit contradiction, neutral and entailment labels")
        self.tokenizer = Tokenizer.from_file(str(root/"tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=min(256,cfg.get("max_position_embeddings",256)))
        self.tokenizer.enable_padding(pad_id=int(cfg.get("pad_token_id",0)))
        provider = "CUDAExecutionProvider" if device=="cuda" else "CPUExecutionProvider"
        if provider not in ort.get_available_providers():
            raise ValueError(f"Unavailable ONNX provider: {provider}")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        model = root/"model.onnx" if (root/"model.onnx").exists() else root/"model_optimized.onnx"
        self.session = ort.InferenceSession(str(model),sess_options=opts,providers=[provider])
        if self.session.get_providers()[0]!=provider:
            raise ValueError("ONNX runtime fell back to a different device")

    def run(self, inputs):
        np = self.np
        outputs = []
        for offset in range(0,len(inputs),16):
            batch = self.tokenizer.encode_batch(inputs[offset:offset+16])
            feed = {"input_ids":[t.ids for t in batch],"attention_mask":[t.attention_mask for t in batch],
                    "token_type_ids":[t.type_ids for t in batch]}
            values = {arg.name:np.asarray(feed[arg.name],dtype=np.int64 if arg.type=="tensor(int64)" else np.int32)
                      for arg in self.session.get_inputs() if arg.name in feed}
            result = self.session.run(None,values)[0]
            if self.mode=="embed" and result.ndim==3:
                mask = np.asarray(feed["attention_mask"])[:,:,None]
                result = (result*mask).sum(1)/np.maximum(1,mask.sum(1))
            if result.ndim!=2 or len(result)!=len(batch) or not np.isfinite(result).all():
                raise ValueError("Unexpected ONNX output")
            outputs.append(result)
        return np.concatenate(outputs)

    def embed(self,texts):
        x = self.run(texts)
        return x/self.np.maximum(1e-12,self.np.linalg.norm(x,axis=1,keepdims=True))

    def score(self,pairs):
        logits = self.run(pairs)
        if self.mode=="rerank":
            if logits.shape[1]!=1:
                raise ValueError("Expected a one-logit cross encoder")
            return logits[:,0].tolist()
        if logits.shape[1]!=3 or sorted(self.labels.values())!=[0,1,2]:
            raise ValueError("Invalid NLI label indices")
        p = self.np.exp(logits-logits.max(axis=1,keepdims=True))
        return [dict((label,float(row[j]/row.sum())) for label,j in self.labels.items()) for row in p]
