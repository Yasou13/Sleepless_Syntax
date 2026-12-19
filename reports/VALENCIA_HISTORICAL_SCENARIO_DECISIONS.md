# Valencia historical flood scenario: defensible rules

Reviewed: 2026-12-19

## Decision

Do not call the existing low/medium/high scenarios "good/median/bad" or attach probabilities to them. They are not calibrated likelihoods. Replace them in the historical event view with a dated **observed damage reference** and clearly named **passability sensitivity cases**.

The event observed at satellite acquisition time is not a single instant on 29 October. AOI03 grading imagery was acquired on 31 October 2024 at 10:22 UTC; label the map with that observation time and the source version. Population (WorldPop 2025) and OSM network are later snapshots, so describe access as a retrospective estimate under a mixed-vintage dataset.

For the web comparison, weight core demand by the area of each 100 m WorldPop cell inside the official CEMS AOI03 Horta Sud boundary. The current core remains its configured demo rectangle; only its overlap with AOI03 is counted (estimated population 312,987), so this is not the whole Horta Sud population and not a count of residents inside flooded polygons. The population values are model estimates. Use the Generalitat official public-hospital inventory as the destination set (9 mapped locations); event-time availability is unknown and is assumed only for the route-access calculation. Do not count unverified OSM-only hospital-tagged points as verified public hospitals.

## Road interpretation

Copernicus `transportationL.damage_gra` is observed damage grading, not an observed traffic status. Its `Possibly damaged` class means lower confidence in image interpretation; it does not mean minor damage. `Damaged` covers a wide severity band, and `Destroyed` describes severe physical damage. None of these attributes alone specifies vehicle passability, direction, time of closure, or reopening.

Use separate map layers and three ordered cases. These are scenario bounds, not probability quantiles. The middle case is the **best-supported central reconstruction**; we cannot prove it is statistically the most likely or closest to ground truth without segment-level passability observations.

1. **Lower-impact / documented disruption:** apply only official, dated DGT/Ministry closures that can be matched to OSM. Display all matched CEMS road records, but let them have no network effect. This is a lower bound because the official status sources are not a complete local street inventory.
2. **Central / evidence-informed reconstruction:** apply those official closures; treat CEMS `Destroyed` as closed and `Damaged` as slow. Do not apply `Possibly damaged` in the central calculation because it flags interpretation confidence rather than a damage severity level. This is the most defensible central rule available from current evidence, but it is not validated ground truth.
3. **Higher-impact / cautious stress test:** apply official closures; treat CEMS `Destroyed` and `Damaged` as closed; treat `Possibly damaged` as slow. This explores the consequence of more severe passability assumptions without presenting uncertain imagery interpretation as confirmed damage.

The progression is monotone in road impact by construction. Label the latter two as modeled passability assumptions in the legend and tooltip; never as CEMS-reported closure or speed. Keep the source damage class visible in all three scenarios.

The proposed mapping is deliberately monotone for known damage grades: destroyed removes a segment from the scenario graph; damaged increases travel time; uncertainty is isolated and toggled. Any DGT closure takes precedence over these grades. Bridges/tunnels need a separate uncertainty flag because the imagery grade does not determine structural safety or emergency vehicle clearance.

Before effects enter the optimizer, crosswalk each CEMS geometry to physical OSM segments in the local metric CRS. Preserve all directed/key edges for a physical segment. The current build records match distance, source feature ID/class, OSM segment ID, ambiguity, and unmatched records. It yielded 3,638 unambiguous physical-segment matches; 11 ambiguous records were excluded. These are matching results, not validation of actual passability.

## Hospital interpretation

Use the Generalitat Valenciana public hospital inventory as the authoritative public-facility location baseline (CC BY); retain OSM-only facilities separately only if they are independently verified as hospitals serving emergency cases. Keep opening status and capacity separate from the facility inventory: the dataset documents hospitals, not their hour-by-hour operating status during the flood.

For event context, the 30 October Conselleria update reported emergency hospital and out-of-hospital activity operating normally across health departments. Use this only as a department-level operational statement. Do not infer every hospital's full service availability or capacity from it. The current access comparison uses only the 9 Generalitat public-hospital locations; their event-time status remains unknown and they are assumed open only for this route-access counterfactual. Do not disable hospitals without an explicitly sourced facility closure/impact record. Road closures can still cut off access to a hospital that is operating.

For the current Valencia South pilot, **zero official public hospitals intersect the CEMS observed flood extent**. The separate hospital-outage sensitivity therefore disables none. Do not force an artificial closure just to make the high-impact scenario look worse. A polygon intersection is exposure evidence, not proof of an outage; require a dated facility-level record or explicitly labeled sensitivity assumption before disabling any hospital.

The 6 November report about 57 affected primary care centers (47 reopened, 10 served from alternatives) refers to primary care centers, not hospitals. If those clinics are modeled later, keep them as a separate facility type and represent alternate service points explicitly rather than closing a hospital.

## Presentation language

Use: "Observed satellite damage is used as evidence; passability is tested under explicit sensitivity rules. The reference network combines 2024 event mapping with a later road inventory and 2025 population estimates. We estimate population gaining access under each modeled intervention; we do not claim observed patient journeys or guaranteed service."

Avoid: "Copernicus says the road was closed", "median event outcome", "hospital closed" without hospital-level dated source, and "people rescued/saved".

## Sources

- Generalitat Valenciana public hospital inventory, CSV/GPKG/WFS, CC BY: https://datos.gob.es/es/catalogo/a10002983-sistema-valenciano-de-salud-centros-sanitarios-hospitales1
- Copernicus EMS transportation layer attributes and damage grade definitions: https://mapping.emergency.copernicus.eu/about/rapid-mapping-manual/product-overview/what-is-delivered-in-a-product/vector-package/group-c-asset-layers/transportation/
- Copernicus EMS damage assessment, interpretation uncertainty, and remote sensing limitations: https://mapping.emergency.copernicus.eu/about/rapid-mapping-manual/detection-methods-damage-assessment/
- Conselleria update, as reported 30 October: https://www.apuntmedia.es/noticies/societat/atencio-d-urgencies-hospitalaries-mante-normalitat-tots-departaments-salut_1_1741464.amp.html
- Generalitat/Ministry 6 November health-center update: https://www.san.gva.es/documents/d/sanidad/recomendaciones_vacunacion_danavalencia
- Ministry of Transport 31 October road status: https://www.lamoncloa.gob.es/serviciosdeprensa/notasprensa/transportes-movilidad-sostenible/paginas/2024/311024-oscar-puente-efectos-dana.aspx
- Ministry of Transport 6 November reopening/repair status: https://www.lamoncloa.gob.es/serviciosdeprensa/notasprensa/transportes-movilidad-sostenible/paginas/2024/061124-reconstruccion-infraestructuras-dana.aspx
