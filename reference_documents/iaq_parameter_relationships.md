# IAQ Parameter Relationships — Physical Basis and Occupancy Coupling (Referenced)

Scope: the six parameters captured by the BPS sensors — CO2, CO, PM2.5, PM10,
temperature (T), relative humidity (RH%). This note documents the physically /
physiologically grounded relationships between them and how room occupancy
(number of people and their activity) drives them. Each claim is tied to an
authoritative source listed at the bottom.

--------------------------------------------------------------------------------
## 1. Temperature ↔ Relative Humidity (physics: psychrometrics)

RELATIONSHIP: Inverse, at constant water-vapour content.

Relative humidity is the ratio of the water vapour actually in the air to the
maximum the air can hold at that temperature (the saturation amount). The
saturation capacity rises steeply with temperature. Therefore, if the absolute
(actual) moisture content stays fixed and temperature rises, RH% falls; if
temperature falls, RH% rises — potentially to condensation at the dew point.

> "The relation between Relative Humidity (RH) and Temperature (T) is an inverse
> relation. ... increasing temperature will increase the capacity of air to hold
> more water vapour and therefore decreases the RH." — IFLA / preventive
> conservation [S1]

> "The same amount of water vapor results in higher relative humidity in cool air
> than warm air. ... The amount of water vapor needed to achieve saturation
> increases as the temperature increases." — Wikipedia, Humidity (summarising
> standard psychrometrics) [S2]

> "as the air temperature increases, the amount of moisture that can be held in
> dry air also increases. ... Relative humidity ... is the ratio of the amount of
> moisture in the air to the maximum amount of moisture the air can hold at a
> given temperature." — Penn State EGEE 102 [S3]

PRACTICAL CONSEQUENCE FOR THE SENSORS:
- A rise in T with a simultaneous drop in RH%, where absolute humidity is roughly
  unchanged, is the expected *physical* signature — not necessarily an anomaly.
- A rise in BOTH T and RH% together implies the actual moisture load increased
  (added water vapour), e.g. from occupants (respiration/perspiration) or an
  external moisture source. This decoupling from the pure psychrometric inverse
  is itself an occupancy/event signal.

--------------------------------------------------------------------------------
## 2. CO2 ↔ Occupancy (physiology + mass balance): the strongest coupling

RELATIONSHIP: Indoor CO2 above outdoor baseline is driven almost entirely by
human metabolic CO2 generation, diluted by ventilation. It is the canonical
proxy for occupancy density relative to ventilation rate per person.

Occupant CO2 generation rate (ASHRAE Fundamentals equation):

    V_CO2 = 0.00276 · A_D · M · RQ / (0.23·RQ + 0.77)      (L/s per person)

where A_D = DuBois body surface area (m²), M = metabolic rate (met, i.e. activity
level), RQ = respiratory quotient (~0.85 on a typical US diet). A_D depends on
height and body mass. [S4]

Key physiological consequence: CO2 output scales with (a) number of people and
(b) their activity level. Children generate less than adults (smaller body
surface area); the same room full of physically active occupants generates more
CO2 than seated ones. [S4]

Mass-balance / tracer-gas view: because occupants are the dominant indoor source,
steady-state indoor CO2 above outdoors ≈ (per-person generation) / (outdoor-air
ventilation rate per person). This is why CO2 is used to *estimate* ventilation
rates and to control outdoor-air dampers. [S4][S5]

IMPORTANT CAVEAT (authoritative): CO2 is an indicator of ventilation PER PERSON
and of occupancy — it is NOT a direct, comprehensive indicator of overall indoor
air quality, because it does not capture pollutants from non-occupant sources
(PM, VOCs, CO) or the effect of filtration.

> "Indoor CO2 concentrations have been prominent in discussions of building
> ventilation and indoor air quality (IAQ) since the 18th century. ... the use of
> indoor CO2 to estimate ventilation rates and to control outdoor air
> ventilation." — Persily / NIST, ASHRAE Journal [S4]

> ASHRAE position: indoor CO2 should be used as a tool to help understand
> ventilation and IAQ, not treated as a direct IAQ metric on its own. — ASHRAE
> Position Document / NIST summary [S5][S6]

> "Comfort (odor) criteria are likely to be satisfied if the ventilation rate is
> set so that 1000 ppm CO2 is not exceeded." — ANSI/ASHRAE Standard 62
> interpretation [S6]  (NB: the BPS plan uses 1000 ppm, consistent with this; and
> explicitly notes CO2 is a comfort guideline, not a health standard.)

PRACTICAL CONSEQUENCE FOR THE SENSORS:
- Rising CO2 during occupied hours = people present and/or insufficient
  ventilation. Falling CO2 toward the outdoor baseline (~400–450 ppm) = room
  emptying or ventilation increasing (window/door opened — consistent with the
  BPS response action of opening a window + door).
- CO2 is the primary occupancy detector among these six parameters.

--------------------------------------------------------------------------------
## 3. Occupancy ↔ Temperature and Humidity (sensible + latent heat)

RELATIONSHIP: People add both sensible heat (raising T) and latent heat /
moisture via respiration and perspiration (raising absolute humidity, hence RH%
if T is held). So in an occupied, under-ventilated room you expect CO2, T and
RH% to rise together — a *correlated* multi-parameter signature of occupancy.

This is the mechanistic reason the "both T and RH% rise together" case in
Section 1 maps onto occupancy: the added latent load comes from the same people
generating the CO2. (Grounded in the same psychrometric framework [S1][S2][S3]
and the metabolic basis of occupant heat/moisture/CO2 output [S4].)

PRACTICAL CONSEQUENCE:
- Correlated rise in {CO2, T, RH%} → occupancy increasing / ventilation
  inadequate. This is a more robust occupancy indicator than any single channel.
- When a window/door is opened (BPS response action), expect CO2 to fall and T/RH
  to move toward outdoor values.

--------------------------------------------------------------------------------
## 4. Occupancy ↔ Particulate Matter (PM2.5, PM10): resuspension

RELATIONSHIP: Human activity (walking, movement) resuspends settled dust,
raising indoor PM — especially coarser PM10. Indoor PM also comes from cooking,
combustion, and outdoor infiltration, but occupant movement is a direct
occupancy-linked source.

> "Indoor PM levels are dependent on several factors including outdoor levels,
> infiltration, types of ventilation and filtration systems used, indoor sources,
> and personal activities of occupants." — US EPA, Indoor Particulate Matter [S7]

> "Indoor PM can be generated through cooking, combustion activities ... and some
> hobbies." — US EPA [S7]

PM ↔ HUMIDITY coupling (experimental, school classroom): higher humidity
suppresses resuspension of settled particles caused by occupants walking.

> "both ... the resuspension concentration and resuspension factor reveal a linear
> negative correlation to humidity increase." — Zhang et al., classroom
> resuspension chamber study (IJERPH/MDPI) [S8]

PRACTICAL CONSEQUENCE FOR THE SENSORS:
- A PM spike coincident with the start of occupied hours (and with CO2 rising) is
  consistent with occupant-driven resuspension rather than an outdoor event.
- PM that tracks the OUTDOOR sensor baseline instead indicates infiltration, not
  an indoor/occupancy source. (The BPS system records an outdoor rooftop sensor
  per school precisely to establish this baseline.)
- Low RH% tends to amplify resuspension; so a dry, busy classroom can show higher
  PM than a humid one at equal activity. [S8]

--------------------------------------------------------------------------------
## 5. CO — the exception: NOT occupancy-driven

RELATIONSHIP: Carbon monoxide indoors comes from incomplete combustion
(malfunctioning furnaces/boilers, gas ranges, vehicle exhaust drawn in), NOT from
normal human presence. It does not correlate with occupancy the way CO2 does.
This is why the BPS plan treats CO as a health-based, instantaneous-threshold
alarm (action at 4 ppm) rather than a running-average comfort/occupancy signal.
(Per the BPS plan and EPA/WHO CO standards; combustion-source basis is standard
IAQ guidance.)

PRACTICAL CONSEQUENCE: CO rising WITHOUT a corresponding CO2/occupancy rise points
to a combustion-source fault, not people — an important discriminator for anomaly
logic.

--------------------------------------------------------------------------------
## 6. Summary matrix (direction of expected co-movement)

| Driver / event                | CO2 | CO  | PM2.5/PM10 | T   | RH% |
|-------------------------------|-----|-----|------------|-----|-----|
| More occupants (seated)       | ↑↑  |  –  | ↑ (resusp.)| ↑   | ↑   |
| More occupants (active)       | ↑↑↑ |  –  | ↑↑         | ↑↑  | ↑↑  |
| Window + door opened (vent.)  | ↓   |  –  | → outdoor  | →out| →out|
| Temperature rises, no moisture added | – | – | ↑ (if dry) | ↑ | ↓ (inverse) |
| Added moisture (people/source)| (↑) |  –  | ↓ (humid)  | –   | ↑   |
| Combustion fault              |  –  | ↑↑  | ↑ (smoke)  | (↑) | –   |
| Outdoor PM infiltration       |  –  |  –  | ↑ (tracks outdoor) | – | – |

"–" = not primarily affected; "→out" = moves toward outdoor baseline.
Use these as expected-correlation priors; deviations from them are candidate
anomalies.

--------------------------------------------------------------------------------
## Sources

[S1] IFLA, "How to apply efficient preventive conservation strategies in your
     climate." https://www.ifla.org/how-to-apply-efficient-preventive-conservation-strategies-in-your-climate/
     — RH–T inverse relation at constant absolute humidity.

[S2] Wikipedia, "Humidity." https://en.wikipedia.org/wiki/Humidity
     — standard psychrometric statement; saturation capacity vs temperature.

[S3] Penn State, EGEE 102 "Energy Conservation for Environmental Protection."
     https://www.e-education.psu.edu/egee102/node/2102
     — psychrometric chart; absolute vs relative humidity definitions.

[S4] Persily, A. (NIST), "A New Approach to Estimating Carbon Dioxide Generation
     Rates from Building Occupants," ASHRAE Journal 59(7):64–66, 2017.
     https://pmc.ncbi.nlm.nih.gov/articles/PMC5907511/
     — occupant CO2 generation equation; dependence on body size, activity (met),
       RQ; CO2 used for ventilation-rate estimation and control.

[S5] Persily, A. (NIST), "ASHRAE CO2 Position Document" summary.
     https://tsapps.nist.gov/publication/get_pdf.cfm?pub_id=934476
     — indoor CO2 as ventilation/IAQ tool, tracer-gas use, occupancy context.

[S6] ANSI/ASHRAE Standard 62, Interpretation IC 62 (odor/comfort criteria,
     1000 ppm). https://www.ashrae.org/File%20Library/Technical%20Resources/Standards%20and%20Guidelines/Standards%20Intepretations/62-89-07.pdf
     and ASHRAE Indoor CO2 Position Brief:
     https://www.ashrae.org/file%20library/about/government%20affairs/public%20policy%20resources/briefs/ppib-indoor-co2.pdf

[S7] US EPA, "Indoor Particulate Matter."
     https://www.epa.gov/indoor-air-quality-iaq/indoor-particulate-matter
     — indoor PM sources incl. occupant activities, cooking, combustion,
       infiltration; indoor PM can exceed outdoor.

[S8] Zhang et al., "Study on Characteristics of Particulate Matter Resuspension
     in School Classroom through Experiments Using a Simulation Chamber:
     Influence of Humidity," Int. J. Environ. Res. Public Health, 2021.
     https://pubmed.ncbi.nlm.nih.gov/33799654/
     — occupant walking resuspends classroom PM; resuspension has a linear
       negative correlation with humidity.

Note on BPS alignment: the thresholds and response actions in the BPS Indoor Air
Quality Monitoring and Response Action Plan (CO2 1000 ppm comfort guideline;
CO 4 ppm instantaneous health action; window+door+purifier for ventilation) are
consistent with [S4][S5][S6]. The plan itself is a secondary/operational source,
not a physics authority.
