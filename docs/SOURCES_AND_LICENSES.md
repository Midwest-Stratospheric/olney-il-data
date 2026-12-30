# Sources and licenses

Distances are from Olney, Illinois (38.7306, -88.0853).

| Source | What we use | Station or area | License / terms |
|---|---|---|---|
| National Weather Service API, https://api.weather.gov | Current observations, forecast, active alerts | Olney-Noble Airport KOLY, about 8.3 km; forecast grid ILX 104,10 | U.S. government work, public domain |
| Iowa Environmental Mesonet ASOS archive, https://mesonet.agron.iastate.edu | Hourly and daily airport history | OLY / KOLY Olney-Noble Airport, about 8.3 km | Redistributed NWS ASOS data. Credit the Iowa Environmental Mesonet and NWS |
| NOAA NCEI GHCN-Daily, https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily | Daily climate history and CoCoRaHS precipitation | OLNEY 2 S USC00116446, about 3.4 km; OLNEY 1.5 NE US1ILRC0006, about 2.5 km; OLNEY 0.3 ESE US1ILRC0008, about 0.4 km | U.S. government work, public domain. CoCoRaHS observations are distributed through GHCN-Daily |
| NOAA NCEI 1991-2020 daily normals | Climate normals, including growing degree day normals | OLNEY 2 S | U.S. government work, public domain |
| NASA POWER, https://power.larc.nasa.gov | Soil wetness, soil temperature, evapotranspiration energy flux, land evaporation, solar radiation | Grid point at Olney. Model and satellite product, not a ground station | NASA POWER data are publicly available. Credit NASA POWER |
| U.S. Drought Monitor, https://droughtmonitor.unl.edu | Weekly county drought area | Richland County, FIPS 17159 | Credit the National Drought Mitigation Center, USDA, and NOAA |
| AirNow, https://www.airnow.gov | Hourly air quality | KNIGHT_P, Illinois EPA, about 85.5 km; Evansville-Buena Vista, Indiana, about 91.2 km; Terre Haute-Lafayette Ave, Indiana, about 102.7 km | AirNow data are preliminary. Credit AirNow and the reporting agency |
| U.S. EPA UV index forecast, Envirofacts | Hourly UV index forecast | Olney, IL | U.S. government work, public domain |
| U.S. Geological Survey water services, https://waterservices.usgs.gov | Gage height and discharge | Eight gauges from about 21 km to 60 km | U.S. government work, public domain |
| NOAA Storm Prediction Center, https://www.spc.noaa.gov | Daily storm reports | Reports within 120 km of Olney | U.S. government work, public domain |
| University of Wyoming sounding archive, https://weather.uwyo.edu | Upper-air indices | KILX Lincoln, IL, station 74560, about 191 km | Credit the University of Wyoming and the originating radiosonde observation |
| USDA NASS Illinois county estimates | Corn, soybean, and winter wheat acres, yield, and production | Richland County | U.S. government work, public domain |
| Calculated | Sunrise, sunset, daylight, moon phase | Olney coordinates | Calculated with NOAA solar equations. Moon phase is approximate |

No Aerostratospheric Olney observing station is included, because none was found. Casey station data are not mixed into this Olney dataset.

## Notes

- Missing source values are blank.
- NASA POWER fill values (-999) are treated as missing.
- GHCN-Daily values with a quality flag are omitted.
- Evapotranspiration in millimeters is converted from the POWER evapotranspiration energy flux in MJ/m^2/day by dividing by 2.45.
- Growing degree days use the corn method: daily maximum capped at 86 F, daily minimum floored at 50 F, average minus 50, and not below zero. A base-50 and base-40 accumulation without the corn caps is also stored.
- Frost dates are computed from OLNEY 2 S daily minimum temperatures.
