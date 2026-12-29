# Licence of the data in this folder

`figueira_896-296_L2_20261203_20261215.json.gz` is the unmodified CoverageJSON (gzip-compressed) of the
Instituto Hidrografico (Portugal) tide gauge Figueira da Foz - C (station 896-296), collection `tide_obs_nrt`,
level L2, five-minute sea surface height relative to the Portuguese chart datum (ZH Portugal, EPSG:10349), UTC,
3 to 15 December 2026. It was retrieved by the author on 17 December 2026 from

    https://ogcapi.hidrografico.pt/collections/tide_obs_nrt/instances/l2/locations/896-296?f=json&datetime=2026-12-03T00:00:00Z/2026-12-15T23:55:00Z

(SHA-256 of the uncompressed file: 1236bdad2aab0751ede2a0470bea9ff6b53f81f2eeecc67123783c64e72162ef). The live
service keeps a 15-day window, so the same request will later return other data.

Source: Instituto Hidrografico, Portugal. Licence: Creative Commons Attribution-NonCommercial 4.0 International
(CC BY-NC 4.0, https://creativecommons.org/licenses/by-nc/4.0/). These data are not covered by the software's MIT
License. They are kept here only so that `experiments/figueira_gauge_check.py` can be rerun; research use only, not
for navigation or operations.
