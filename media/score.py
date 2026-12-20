"""A thirty-second stereo cue with bowed harmonics and felt piano."""
from pathlib import Path
import wave
import numpy as np

rate = 44100
rng = np.random.default_rng(32)
mix = np.zeros((30*rate, 2))
def voice(start, freq, length, gain, pan, bow=False):
    i = round(start*rate)
    dest = mix[i:i+round(length*rate)]
    t = np.arange(len(dest))/rate
    phase = 2*np.pi*freq*t
    if bow:
        phase += .08*np.sin(2*np.pi*4.1*t)
        a = (np.sin(phase)+.21*np.sin(2*phase)+.13*np.sin(3*phase))
        a *= np.sin(np.pi*t/length)**1.6
    else:
        a = sum(np.sin(phase*n*(1+.00013*n*n))*np.exp(-4*t*n**.6/length)/n**1.5 for n in range(1,7))
        a *= (1-np.exp(-130*t))*np.minimum(1,(length-t)*5)
    dest += a[:,None]*gain*np.sqrt([1-pan,pan])

for i,(s,b) in enumerate([(0,73.416),(5,58.27),(11,65.406),(16,55),(23,73.416)]):
    for k,r in enumerate([.5,1,1.5,2.003,3]):
        voice(max(0,s-1),b*r,8,.14/(1+k*.43),.25+.125*k,True)
    voice(s+.09,b,4,.15,.46)
    voice(s+.05,b*4,5,.085,.6)
for i,(s,n) in enumerate([(1.2,69),(3.4,65),(6.8,64),(8.6,62),(12,60),(14,67),(17,64),(19.4,65),(20.6,64),(23.8,62),(25,69),(26.6,74)]):
    voice(s,440*2**((n-69)/12),5,.084,.3+.37*(i%2))
for gap in [.142,.239,.391,.619]:
    n = int(rate*gap)
    mix[n:] += mix[:-n,::-1]*.16
mix[-rate*2:] *= np.linspace(1,0,rate*2)[:,None]
Path('public').mkdir(exist_ok=True)
with wave.open('public/score.wav','wb') as w:
    w.setparams((2,2,rate,0,'NONE',''))
    w.writeframes((mix*23000/np.max(abs(mix))).astype('<i2').tobytes())
