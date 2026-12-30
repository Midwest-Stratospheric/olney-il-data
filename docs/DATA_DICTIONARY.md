# Data dictionary

Blank means the source did not report a value.

## stations.csv

| Column | Meaning |
|---|---|
| station_id | Source station identifier |
| name | Station name |
| kind | Observation, grid, forecast, county, or gauge |
| latitude, longitude | Station coordinates when published |
| distance_km_from_olney, distance_mi_from_olney | Distance from Olney, IL (38.7306, -88.0853) |
| used_for | Role in this dataset |
| reference_point | Olney reference coordinates |

## observations_hourly_recent.csv and observations_hourly.parquet

| Column | Meaning |
|---|---|
| station_id | KOLY |
| station_name | Olney-Noble Airport |
| valid_utc | Observation time, UTC |
| temperature_f, dewpoint_f | Air temperature and dew point, F |
| relative_humidity_pct | Relative humidity, percent |
| wind_direction_deg | Wind direction, degrees |
| wind_mph, wind_gust_mph | Wind speed and gust, mph |
| precip_1h_in | Precipitation in the hour, inches |
| altimeter_inhg | Altimeter setting, inches of mercury |
| visibility_mi | Visibility, miles |
| sky_cover | Sky cover code |
| weather_codes | Present weather codes |

## climate_daily_olney_2s.csv

| Column | Meaning |
|---|---|
| date | Local climate date |
| tmax_f, tmin_f, tavg_f | Daily maximum, minimum, and their average, F |
| prcp_in | Precipitation, inches |
| snow_in | Snowfall, inches |
| snow_depth_in | Snow depth, inches |

## airport_daily.csv

Daily summary for Olney-Noble Airport: tmax_f, tmin_f, precip_in, max_gust_mph, min_rh_pct, max_rh_pct, avg_wind_mph.

## precipitation_cocorahs.csv

Daily precipitation, snowfall, and snow depth for CoCoRaHS stations US1ILRC0006 and US1ILRC0008.

## climate_normals_daily.csv

1991-2020 daily normals for OLNEY 2 S: tavg_normal_f, tmax_normal_f, tmin_normal_f, gdd_base50_normal_f, gdd_base50_86_normal_f, prcp_normal_in (median daily precipitation), ytd_prcp_normal_in, mtd_prcp_normal_in, snow_ytd_normal_in.

## soil_et_daily.csv

NASA POWER daily values for the Olney grid point.

| Column | Meaning |
|---|---|
| t2m_c, t2m_f | Air temperature at 2 m |
| precip_mm, precip_in | Corrected precipitation |
| root_zone_soil_wetness, surface_soil_wetness, profile_soil_wetness | Soil wetness fraction, 0 to 1 |
| soil_temp_layer1_c, soil_temp_layer1_f | Soil temperature, first layer |
| earth_skin_temp_c | Earth skin temperature, C |
| evapotranspiration_mj_m2 | Evapotranspiration energy flux, MJ/m^2/day |
| evapotranspiration_mm | Same flux converted to mm/day |
| evaporation_land_mm | Land evaporation, mm/day |
| solar_radiation_mj_m2 | All-sky surface shortwave radiation, MJ/m^2/day |
| wind_2m_m_s | Wind speed at 2 m |
| relative_humidity_pct | Relative humidity at 2 m |

## drought_weekly_richland.csv

Weekly U.S. Drought Monitor percent of Richland County area: none_pct, d0_pct, d1_pct, d2_pct, d3_pct, d4_pct. The D0 through D4 percentages are cumulative, so d0_pct includes D1 through D4.

## air_quality_hourly.csv

site_id, site_name, agency, observed_local, utc_offset_hours, parameter, unit, value.

## uv_hourly_forecast.csv

EPA hourly UV index forecast for Olney: forecast_local, uv_index, collected_utc.

## rivers_latest.csv and rivers_daily.csv

USGS site, parameter, value, unit, time, and distance. Daily file has discharge_cfs and gage_height_ft.

## growing_degree_days.csv

| Column | Meaning |
|---|---|
| source_station | OLNEY 2 S when both temperatures exist, otherwise Olney-Noble Airport |
| gdd_corn_50_86 | Corn growing degree days, base 50 F, cap 86 F |
| gdd_base50, gdd_base40 | Growing degree days without the corn caps |
| cumulative_gdd_corn_calendar_year | Running corn GDD total since January 1 |

## frost_dates.csv

For each year: last spring and first fall date at or below 32 F and at or below 28 F, and the growing-season length in days.

## usda_crop_estimates_richland.csv

crop, year, county, area planted and harvested in acres, yield per acre, production, source PDF, and release date.

## upper_air_soundings.csv

Sounding time and indices from KILX: Showalter index, lifted index, SWEAT, K index, total totals, most-unstable CAPE and CIN, precipitable water, and lifted condensation level height.

## spray_fieldwork_screening.csv

Forecast hour, temperature, wind, humidity, precipitation chance, screening label, and notes. Screening range used here: wind from 3 to 10 mph, precipitation chance under 30%, and relative humidity not under 40%. This is not a spray recommendation.

## sun_moon.csv

Calculated sunrise, sunset, solar noon, daylight hours, and approximate moon phase for Olney.
