---
license: cc-by-4.0
pretty_name: Olney, Illinois Open Dataset
language:
  - en
tags:
  - weather
  - climate
  - agriculture
  - illinois
  - olney
  - drought
  - soil
  - time-series
  - tabular
size_categories:
  - 100K<n<1M
configs:
  - config_name: airport_daily
    default: true
    data_files:
      - split: train
        path: data/airport_daily.parquet
  - config_name: climate_daily_olney_2s
    data_files:
      - split: train
        path: data/climate_daily_olney_2s.parquet
  - config_name: observations_hourly
    data_files:
      - split: train
        path: data/observations_hourly.parquet
  - config_name: soil_et_daily
    data_files:
      - split: train
        path: data/soil_et_daily.parquet
  - config_name: drought_weekly_richland
    data_files:
      - split: train
        path: data/drought_weekly_richland.parquet
  - config_name: growing_degree_days
    data_files:
      - split: train
        path: data/growing_degree_days.parquet
  - config_name: rivers_daily
    data_files:
      - split: train
        path: data/rivers_daily.parquet
---

# Olney, Illinois open dataset

Ongoing local dataset for Olney, Illinois and Richland County, published by Aerostratospheric.

- Live page: https://www.aerostratospheric.com/olney-data.html
- Code, collector, and full files: https://github.com/Midwest-Stratospheric/olney-il-data

The dataset includes airport observations and history, cooperative climate history back to 1893, 1991-2020 normals, CoCoRaHS precipitation, NASA POWER soil moisture, soil temperature, and evapotranspiration, Richland County drought, nearby air quality, the Olney UV index forecast, USGS river gauges, growing degree days, frost dates, severe weather alerts, storm reports, sun and moon times, upper-air indices from KILX, and USDA county crop estimates.

Each source station is listed with its distance from Olney in `data/stations.csv`. Aerostratospheric does not operate a public observing station in Olney.

A GitHub Actions workflow updates the GitHub repository every hour. This Hugging Face dataset is synced from that repository by a scheduled workflow.

## Citation

Aerostratospheric (2026). Olney, Illinois open dataset. https://github.com/Midwest-Stratospheric/olney-il-data
