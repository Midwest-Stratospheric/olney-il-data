# Olney, Illinois open dataset

Ongoing local dataset for Olney, Illinois and Richland County, published by Aerostratospheric.

- Live page: https://www.aerostratospheric.com/olney-data.html
- Code and data: https://github.com/Midwest-Stratospheric/olney-il-data
- Hugging Face: https://huggingface.co/datasets/aerostratospheric/olney-il-data

A GitHub Actions workflow collects the tables on a schedule and commits changed files. The Hugging Face dataset is copied from this repository by a scheduled workflow in [Unified-Open-Global-Weather](https://github.com/Midwest-Stratospheric/Unified-Open-Global-Weather). The website page reads `data/latest.json` from this repository, so it stays current without a manual update.

## What is here

| File | Contents | History |
|---|---|---|
| data/latest.json | Snapshot used by the Olney data page: current observation, forecast, alerts, agriculture summaries, stations, and source status | current |
| data/current_observation.json | Latest Olney-Noble Airport observation with a temperature | current |
| data/observations_hourly.parquet | Hourly airport observations, full archive, refreshed once a day; newer rows are in observations_hourly_recent.csv | 2001-07-17 onward |
| data/observations_hourly_recent.csv | Same hourly observations, last 60 days, updated every hour | rolling |
| data/airport_daily.csv | Daily high, low, precipitation, gust, humidity, and wind at Olney-Noble Airport | 2001-07-17 onward |
| data/climate_daily_olney_2s.csv | Daily high, low, precipitation, snow, and snow depth at OLNEY 2 S | 1893-01-01 to the latest GHCN-Daily record |
| data/precipitation_cocorahs.csv | Daily precipitation from Olney CoCoRaHS stations | 2018 onward for OLNEY 1.5 NE |
| data/climate_normals_daily.csv | 1991-2020 daily climate normals for OLNEY 2 S | normals |
| data/soil_et_daily.csv | NASA POWER soil wetness, soil temperature, evapotranspiration, and solar radiation for the Olney grid point | 1981 onward |
| data/drought_weekly_richland.csv | U.S. Drought Monitor weekly area percentages for Richland County | 2000 onward |
| data/air_quality_hourly.csv | Hourly PM2.5, ozone, and related readings from the nearest reporting monitors | collected from recent AirNow hourly files, then appended |
| data/uv_hourly_forecast.csv | EPA hourly UV index forecast for Olney | appended as forecasts are collected |
| data/rivers_latest.csv | Latest USGS gage height and discharge | current |
| data/rivers_daily.csv | USGS daily gage height and discharge | 2000 onward |
| data/growing_degree_days.csv | Daily and calendar-year growing degree days | 1896 onward |
| data/frost_dates.csv | Yearly last spring and first fall frost and freeze dates | from the OLNEY 2 S record |
| data/frost_summary.json | Median 1991-2020 frost and freeze dates | summary |
| data/frost_outlook.json | Forecast nighttime lows and frost/freeze screening | next several nights |
| data/spray_fieldwork_screening.csv | Forecast-hour screening for wind, humidity, and precipitation chance | next 72 hours |
| data/rainfall_totals.json | Recent and year-to-date rainfall totals from reported daily values | current |
| data/usda_crop_estimates_richland.csv | USDA NASS county estimates for corn, soybeans, and winter wheat in Richland County | published county estimates |
| data/upper_air_soundings.csv | Upper-air indices from the KILX Lincoln, Illinois radiosonde | recent soundings, then appended |
| data/alerts_active.json | Active NWS watches, warnings, and advisories for the Olney point | current |
| data/storm_reports_near_olney.csv | SPC storm reports within 120 km | appended |
| data/sun_moon.csv | Calculated sunrise, sunset, daylight, and approximate moon phase | next 16 days |
| data/stations.csv | Source stations, coordinates, and distance from Olney | reference |
| data/status.json | Result of the latest collection for each source | current |

Parquet copies of the CSV tables are written beside them.

## Stations and distance

Distances are great-circle distances from Olney, Illinois (38.7306, -88.0853). See `data/stations.csv`.

Aerostratospheric does not operate a public observing station in Olney. The fixed ground weather station is Aerostratospheric Fixed Weather Station KILCASEY47 in Casey, Illinois, about 64 km from Olney. It is not used as an Olney observation here. The Olney corporate office address already published on https://www.aerostratospheric.com is not an observing site.

The OLNEY 2 S cooperative station record in GHCN-Daily currently ends on 2026-07-07. Later daily temperatures come from Olney-Noble Airport, and later precipitation comes from CoCoRaHS OLNEY 1.5 NE when those stations report. The source station is named on each derived row where stations are combined.

Nearest air-quality monitors are about 85 km or farther from Olney. The KILX radiosonde is about 191 km from Olney. Those distances are listed so the readings are not mistaken for measurements taken in Olney.

## Updates

The collector runs every hour at :17 UTC. A source that fails keeps its previous file, and the failure is recorded in `data/status.json`. Values that a source does not report are left blank. They are not estimated.

## Agriculture

The agriculture tables cover soil wetness and soil temperature, growing degree days, rainfall totals, drought, frost dates and the frost outlook, a forecast screening for spray and field work, evapotranspiration, and USDA county crop estimates. The spray and field-work table is a screening of forecast wind, humidity, and precipitation chance. It is not a spray recommendation.

## Documentation

- [Data dictionary](docs/DATA_DICTIONARY.md)
- [Sources and licenses](docs/SOURCES_AND_LICENSES.md)
- [Citation](docs/CITATION.md)

## License

The compilation, documentation, and collector code are released under CC BY 4.0. See [LICENSE-DATA](LICENSE-DATA). Upstream observations remain subject to the terms of their sources, listed in the sources document. United States government works used here are public domain in the United States.


## Related Aerostratospheric pages

- [Olney data](https://www.aerostratospheric.com/olney-data.html)
- [Research](https://www.aerostratospheric.com/research.html)
- [Data Hub](https://www.aerostratospheric.com/msds-data-hub.html)
