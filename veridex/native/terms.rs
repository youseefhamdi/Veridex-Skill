// Alternate search: character trigram Dice overlap for spelling and OCR variation.
use std::collections::HashSet;
use std::io::{self, BufRead};
fn grams(s:&str)->HashSet<[char;3]> {
    let text:Vec<_> = s.to_lowercase().chars().filter(|c| c.is_alphanumeric()).take(4096).collect();
    text.windows(3).map(|w|[w[0],w[1],w[2]]).collect()
}
fn main() {
    let stdin=io::stdin();
    let mut lines=stdin.lock().lines().map_while(Result::ok);
    if std::env::args().nth(1).as_deref() == Some("--paths") {
        use std::collections::BTreeMap;
        for row in lines {
            let mut adj = BTreeMap::<usize, Vec<usize>>::new();
            for pair in row.split_whitespace() {
                let (a,b) = pair.split_once(':').unwrap();
                adj.entry(a.parse().unwrap()).or_default().push(b.parse().unwrap());
            }
            for (a, next) in &adj {
                for b in next {
                    for c in adj.get(b).into_iter().flatten() {
                        print!("{a}:{b}:{c} ");
                    }
                }
            }
            println!();
        }
        return;
    }
    let n:usize=lines.next().unwrap().parse().unwrap();
    let corpus:Vec<_>=lines.by_ref().take(n).map(|s|grams(&s)).collect();
    for query in lines {
        let q=grams(&query);
        let mut scores:Vec<_>=corpus.iter().enumerate().filter_map(|(i,doc)| {
            let count=q.intersection(doc).count();
            if count==0 {None} else {Some((std::cmp::Reverse(count*200000/(q.len()+doc.len())),i+1))}
        }).collect();
        scores.sort_unstable();
        println!("{}",scores.iter().take(40).map(|x|x.1.to_string()).collect::<Vec<_>>().join(" "));
    }
}
