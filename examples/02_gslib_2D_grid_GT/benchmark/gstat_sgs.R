# Sequential Gaussian simulation of cluster.dat with R gstat, using the same inputs
# given to MUSE and GSLIB sgsim (see inputs/params.json, written by
# script/40_export_benchmark_inputs.py):
#   - weighted normal score transform as in GSLIB nscore (declustering weights);
#   - variogram model fitted by muse_vario (normal score space);
#   - ordinary kriging, octant (quadrant) search, same radius and n. of neighbours;
#   - back transform with linear tails up to zmin/zmax (as GSLIB ltail/utail = 1).
#
# Usage: Rscript gstat_sgs.R <seed> [inputs dir, default inputs]
# Output: gstat_<seed>.out, one value per line, realization after realization,
#         nodes in GSLIB order (x fastest) -> same layout as sgsim_<seed>.out

suppressPackageStartupMessages({
  library(gstat)
  library(jsonlite)
})

args <- commandArgs(trailingOnly = TRUE)
seed <- as.integer(args[1])
inputs <- if (length(args) > 1) args[2] else "inputs"

p <- fromJSON(file.path(inputs, "params.json"))
d <- read.table(file.path(inputs, "cluster_w.dat"), skip = 6, col.names = c("x", "y", "v", "w"))

# weighted normal score (GSLIB nscore: midpoint of the cumulative declustering weights)
ord <- order(d$v)
cw <- cumsum(d$w[ord]) / sum(d$w)
cp <- (cw + c(0, head(cw, -1))) / 2
d$ns <- NA
d$ns[ord] <- qnorm(cp)
table_z <- d$v[ord]
table_y <- d$ns[ord]

# back transform: linear interpolation in the table, linear tails to zmin/zmax
backtr <- function(y) {
  ymin <- min(table_y); ymax <- max(table_y)
  z <- approx(table_y, table_z, xout = y, ties = mean, rule = 2)$y
  lo <- y < ymin
  z[lo] <- p$tails$zmin + (table_z[1] - p$tails$zmin) * pnorm(y[lo]) / pnorm(ymin)
  hi <- y > ymax
  z[hi] <- table_z[length(table_z)] +
    (p$tails$zmax - table_z[length(table_z)]) * (pnorm(y[hi]) - pnorm(ymax)) / (1 - pnorm(ymax))
  z
}

g <- p$grid
grid <- expand.grid(x = g$xmn + (0:(g$nx - 1)) * g$xsiz,
                    y = g$ymn + (0:(g$ny - 1)) * g$ysiz)

m <- vgm(psill = p$vario$partial_sill, model = p$vario$model,
         range = p$vario$range, nugget = p$vario$nugget)

s <- p$search
set.seed(seed)
t0 <- Sys.time()
sim <- krige(ns ~ 1, ~x + y, data = d, newdata = grid, model = m,
             nsim = p$nsim, nmax = s$ndmax + s$nodmax, omax = s$max_per_octant,
             maxdist = s$radius, debug.level = 0)
elapsed <- as.numeric(difftime(Sys.time(), t0, units = "secs"))

vals <- as.matrix(sim[, grep("^sim", names(sim))])
out <- file(sprintf("gstat_%d.out", seed), "w")
writeLines(c("gstat sequential Gaussian simulation", "1", "value"), out)
for (k in seq_len(ncol(vals))) writeLines(sprintf("%.6f", backtr(vals[, k])), out)
close(out)

cat(sprintf("gstat %s | seed %d | %d realizations | %.2f s\n",
            as.character(packageVersion("gstat")), seed, ncol(vals), elapsed))
