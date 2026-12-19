# Pooled counts, two-sided Clopper-Pearson bounds for independent Bernoulli trials.
options(digits=16)
rows <- read.table(file("stdin"), col.names=c("x","n"))
for (i in seq_len(nrow(rows))) {
  x <- rows$x[i]
  n <- rows$n[i]
  stopifnot(n>0, x>=0, x<=n, x==floor(x), n==floor(n))
  cat(binom.test(x,n,conf.level=.95)$conf.int[1:2], "\n")
}
