# Climate data package notes

Acquisition command:

```powershell
python scripts/fetch_climate_bundles.py --start 2009-01-01 --end 2026-12-19 --with-timesfm
```

The dated command above reproduces the downloaded files in `web/public/data/climate_packs/`. Raw API cache
files are written under ignored `data/raw/climate_packs/`; the compact public JSON bundle is kept below
the 5 MB repository limit. See `logs/climate_packs_status.json` for the machine-readable run summary.

## Acquired sources

| Package | Source and data | Kind | Period / count | Main limitation |
|---|---|---|---|---|
| `valencia_jucar_reservoir_weekly` | [CHJ weekly reservoir bulletins](https://www.chj.es/es-es/medioambiente/estadoembalses/Paginas/Estadoembalses.aspx), latest bulletin linked at acquisition | OBSERVED | 2026-12-14; 30 reservoirs | Basin-wide snapshot; does not establish which reservoirs serve the Valencia city network. One week is not a forecast-ready historical series. |
| `valencia_jucar_era5` | [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api), ERA5 daily precipitation, FAO reference ET0, 0–7 cm soil moisture | MODEL_ESTIMATE | 2009-01-01–2026-12-19; 6,562 daily, 216 monthly rows | Reanalysis grid estimate, not local gauges. ET0 is reference ET, not measured actual ET. |
| `manisa_gediz_era5` | Same API and variables at the Manisa/Gediz screening coordinate | MODEL_ESTIMATE | 2009-01-01–2026-12-19; 6,562 daily, 216 monthly rows | Same ERA5 caveats; coordinate is a point sample, not an areal basin average. |
| `valencia_jucar_glofas` | [Open-Meteo Flood API](https://open-meteo.com/en/docs/flood-api), GloFAS daily river discharge | MODEL_ESTIMATE | 2009-01-01–2026-12-19; 6,562 daily rows | Simulated discharge, not a gauge observation. Provider returns a nearby grid point; river identity and hydrologic relevance must be validated before drawing conclusions. |
| `manisa_gediz_glofas` | Same GloFAS API at the Manisa/Gediz screening coordinate | MODEL_ESTIMATE | 2009-01-01–2026-12-19; 6,562 daily rows | Same nearest-cell and river identity caveat. |
| `barcelona_x4_tmax` | [Meteocat XEMA daily open dataset `7bvh-jvq2`](https://analisi.transparenciacatalunya.cat/Medi-Ambient/Dades-meteorol-giques-di-ries-de-la-XEMA/7bvh-jvq2), station X4 El Raval, daily Tmax variable 1001 | OBSERVED | 2009-01-01–2026-12-17; 6,552 representative rows | Published data lags the current date. Rows without `Representatiu` quality status are excluded. |

ERA5 rainfall and ET0 are aggregated by complete calendar month and aligned with monthly mean GloFAS discharge. The implementation exposes the TimesFM 2.5 `forecast_with_covariates` path and compares xreg, univariate TimesFM and simple baselines on rolling origins.
Future rainfall and ET0 are estimated from the same-calendar-month means of each training window. This avoids future-data leakage in hindcasts; the final forecast inputs are explicitly labelled SCENARIO, not weather forecasts.

The Windows CPU run used Python 3.12, PyTorch `2.16.0+cpu`, and TimesFM source commit `ea457bd17a31c7df4d392ceef30bcb170ae1272a` (TimesFM package 3.0.2, 2.5 checkpoint). It produced real 12-month forecasts for both screening points; each handoff has `readiness=READY`, `timesfm_ran=true`, 215 aligned monthly observations, and a rolling backtest with 34 origins, 36-month holdout and 3-month horizon. The 2.5 checkpoint weights were downloaded from Hugging Face. This confirms native Windows CPU execution for this setup; GPU was not used.

Backtest MAE in m³/s: València TimesFM+xreg 0.0174, univariate TimesFM 0.0342, best simple baseline (damped Holt-Winters) 0.0147. XReg improved on univariate TimesFM but did not beat the best simple baseline for this point. Manisa TimesFM+xreg 5.6339, univariate TimesFM 7.2437, best simple baseline 5.9274 (climatology); XReg was slightly better there. These are screening-point GloFAS model estimates, not gauge observations or city water-supply forecasts. The nearby GloFAS river/catchment identity still needs validation, so do not present these as validated basin forecasts.

The 34.3 C and 36.3 C heat values are scenario test thresholds, not Meteocat/AEMET official warning levels.

No population impact, heat exposure, drought status, water shortage, warning, or intervention benefit is
computed by these station/basin data packages. The website source page links the source JSON and shows each
dataset type, period, record count, acquisition state, source URL, license and limitations.

## Pending evidence work

- Verify the GloFAS returned river/catchment identity against a named gauge or authoritative hydrographic
  layer for each point. Keep current labels as screening points until that is done.
- Establish which CHJ reservoirs supply the València pilot and obtain enough historical weekly values for
  reservoir-series backtesting. The current basin bulletin alone does not meet that need.
- Validate the nearby GloFAS river/catchment identity against an authoritative hydrographic layer or named gauge before interpreting either model result as a basin forecast.
- Add the proposed Manisa Gediz erosion screening layer only after DEM, vegetation and rainfall inputs,
  resolution, licenses and index limitations are recorded. It is not part of this acquisition batch.
