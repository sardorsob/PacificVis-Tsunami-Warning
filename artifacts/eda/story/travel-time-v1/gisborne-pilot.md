# Gisborne: a two-resolution GeoClaw pilot

**Research only.** The 2016 Gisborne (Te Araroa) pilot ran to 45 minutes on
both grids. It tests whether one documented fault scenario produces
comparable offshore model signals on 4′ and 2′ computational grids. It
does not reconstruct a verified historical wavefield, test an arrival
criterion, or add an animation to the atlas.

## Inputs and method

[Kubota et al. (2018), Table 1](https://doi.org/10.1029/2018JB015832)
provides the uniform-slip forward scenario based on Global CMT: centroid
179.03° E, 37.19° S, 27.8 km deep; strike/dip/rake 354°/20°/−134°;
45.13 × 21.58 km, slip 1.30 m. The dimensions and slip come from scaling
and moment, not a resolved slip inversion. We use the atlas earthquake
origin (2016-09-01 16:37:57.300 UTC), not the GCMT centroid time, as elapsed
zero. The computed Okada displacement ranges from −0.1861 to +0.0771 m
before writing the input. The GeoClaw TT3 file rounds values to 1 mm;
its readback extrema are −0.186 and +0.077 m. The prescribed deformation
ramps from zero to its static value over one second. This is an input
assumption, not an estimate of rupture duration. At the west probe,
the first native times are 0, 0.2, and 15.840 s (4′) or 0, 0.2, and
7.974 s (2′). The next time step spans the ramp end in both runs, so
neither resolves the one-second source history.

Both simulations use the same pinned, signed NOAA ETOPO2v2c 2′
cell-center elevations and Okada deformation. Longitudes are continuous
across 180° without resampling the underlying elevation cells. The
spherical computational domain is 172–186° E, 43–31° S. The model uses a
resting surface at zero, shallow-water equations, open extrapolation
boundaries, uniform Manning coefficient 0.025, and no tides or Coriolis
forcing. Zero is the model reference surface, not a gauge datum.

## What changed with grid spacing

Three synthetic probes remained wet at both resolutions. Differences
below use the same 45 minute-spaced samples at each probe, from elapsed
0 through 44 min, interpolated within native solver output support.
Peak magnitude is the largest absolute modeled surface displacement
among those samples, not an arrival time.

| Probe (degrees E, N) | 4′ peak magnitude (mm) | 2′ peak magnitude (mm) | Largest paired difference (mm) |
| --- | ---: | ---: | ---: |
| West (177.5, −37.4) | 24.53 | 27.89 | 3.36 |
| East (181.0, −37.8) | 20.07 | 22.65 | 2.58 |
| South (180.0, −39.0) | 14.08 | 16.50 | 2.68 |

These differences measure sensitivity to solver spacing with one fixed
source and bathymetry. They are not error bars or convergence estimates.
Neither grid resolves harbors or local inundation. This pilot does not
separate direct and reflected waves, test boundary sensitivity, explore
fault alternatives, or validate station heights or times. See the
[source audit](event-sources.csv) for the different NOAA model products
and station records. Records used to fit a tsunami source are not
independent validation data for that source.

## Reproduce locally

The [probe series](gisborne-probes.csv) and [run metadata](gisborne-run.json)
come from the [pilot script](../../../../scripts/story/gisborne_pilot.py).
Use the project Python environment and a separate scratch installation of
[Clawpack 5.14.0](https://pypi.org/project/Clawpack/5.14.0/#files)
with its included Fortran sources. This run used the source distribution
whose SHA-256 is `b9f3208fe9e1d834122ae86e2af536a3010435d0d65e6629f360416ea9cffe89`,
and GNU Fortran 16.2.0. Set `CLAW` to the extracted release, `FC` to
the Fortran compiler and `PROJECT_PYTHON` to the project interpreter.
Use a fresh output path; the raw grids, runtime inputs, full probe
records and solver log remain there. `GRID_ROOT` is the local checkout
holding the pinned ETOPO archive, not a download instruction.

```sh
make -C "$CLAW/geoclaw/examples/tsunami/chile2010" CLAW="$CLAW" FC="$FC" \
  CLAW_PYTHON="$PROJECT_PYTHON" FFLAGS="-O2 -ffree-line-length-none -std=legacy" xgeoclaw
PYTHONPATH="$CLAW" "$PROJECT_PYTHON" -m scripts.story.gisborne_pilot \
  --grid-root "$GRID_ROOT" --solver "$CLAW/geoclaw/examples/tsunami/chile2010/xgeoclaw" \
  --output "$RUN_DIR"
```

The example Makefile builds the stock solver only; its Chile source and
configuration are not run. Two executions produced identical numerical
probe values in this environment. Release and independent scientific
validation are separate.
