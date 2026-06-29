#!/usr/bin/env Rscript
# triplex_score.R — score sequences with the Bioconductor `triplex` package.
#
# Usage:
#   Rscript triplex_score.R <infile> [min_score] [p_value] [min_len] [max_len]
#
# <infile> is a headerless TSV with two columns: id <TAB> dna_sequence.
# Emits a TSV to stdout:
#   id  n_triplex  max_score  min_pvalue  best_type
# (max_score/min_pvalue/best_type are NA when no triplex is found.)

suppressWarnings(suppressMessages({
  library(triplex)
  library(Biostrings)
}))

args <- commandArgs(trailingOnly = TRUE)
infile <- args[1]

num_arg <- function(i, default) {
  if (length(args) >= i && nzchar(args[i])) as.numeric(args[i]) else default
}
min_score <- num_arg(2, 15)
p_value   <- num_arg(3, 0.05)
min_len   <- num_arg(4, 6)
max_len   <- num_arg(5, 25)

con <- file(infile, "r")
cat("id\tn_triplex\tmax_score\tmin_pvalue\tbest_type\n")
repeat {
  line <- readLines(con, n = 1)
  if (length(line) == 0) break
  parts <- strsplit(line, "\t", fixed = TRUE)[[1]]
  if (length(parts) < 2) next
  id <- parts[1]
  seq <- gsub("[^ACGTacgt]", "", parts[2])
  seq <- toupper(seq)
  if (nchar(seq) < min_len) {
    cat(sprintf("%s\t0\tNA\tNA\tNA\n", id)); next
  }
  res <- tryCatch(
    triplex.search(DNAString(seq), min_score = min_score, p_value = p_value,
                   min_len = min_len, max_len = max_len),
    error = function(e) NULL
  )
  if (is.null(res) || length(res) == 0) {
    cat(sprintf("%s\t0\tNA\tNA\tNA\n", id)); next
  }
  sc <- score(res); pv <- pvalue(res); ty <- type(res)
  mi <- which.max(sc)
  cat(sprintf("%s\t%d\t%g\t%g\t%d\n", id, length(res), max(sc), min(pv), ty[mi]))
}
close(con)
