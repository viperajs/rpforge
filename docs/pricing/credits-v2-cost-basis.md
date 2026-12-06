# Credits v2 cost basis — PROVISIONAL (modelled)

**No production data is in this file.** Every figure is the modelled cost of a p90 run (`backend/cost_basis_v2.py`). Run `backend/tools/credits_v2_basis.py` on production to replace it; the server will not switch to credits v2 on a provisional basis.

- Credit value `CREDIT_VALUE_EUR` = €0.05, target margin `TARGET_MARGIN` = 0.5: one credit pays for €0.0250 of API cost.
- Credits per action = ceil(cost_p90 / CREDIT_VALUE_EUR / (1 − TARGET_MARGIN)).
- USD → EUR at 0.86 (`USD_TO_EUR`). Costs are every Claude call's recorded tokens at the model's list prices — the figure Admin → Costs shows.
- An action needs 10 delivered runs in the window for its measured p90 to be used; below that the modelled figure is (see `backend/cost_basis_v2.py` `ASSUMPTIONS`).

## The basis: cost_p90 and credits per action

| Action | Delivered runs | Measured p90 + failed | Modelled | Basis cost_p90 | From | Credits |
|---|--:|--:|--:|--:|---|--:|
| Build or update · Standard | 0 | – | €0.233 | **€0.233** | modelled | **10** |
| Build or update · Advanced | 0 | – | €0.721 | **€0.721** | modelled | **29** |
| Build or update · RPForge 2.0 | 0 | – | €0.950 | **€0.950** | modelled | **39** |
| Screenshot → script · Standard | 0 | – | €0.296 | **€0.296** | modelled | **12** |
| Screenshot → script · Advanced | 0 | – | €0.934 | **€0.934** | modelled | **38** |
| Screenshot → script · RPForge 2.0 | 0 | – | €1.212 | **€1.212** | modelled | **49** |
| Fix my script · Standard · up to 60 KB | 0 | – | €0.113 | **€0.113** | modelled | **5** |
| Fix my script · Standard · up to 250 KB | 0 | – | €0.256 | **€0.256** | modelled | **11** |
| Fix my script · RPForge 2.0 · up to 60 KB | 0 | – | €0.380 | **€0.380** | modelled | **16** |
| Fix my script · RPForge 2.0 · up to 250 KB | 0 | – | €0.668 | **€0.668** | modelled | **27** |
| Converter · single file · up to 15k characters | 0 | – | €0.082 | **€0.082** | modelled | **4** |
| Converter · single file · up to 60k characters | 0 | – | €0.265 | **€0.265** | modelled | **11** |
| Converter · single file · up to 250k characters | 0 | – | €0.466 | **€0.466** | modelled | **19** |
| Converter · whole resource · up to 40k characters | 0 | – | €0.432 | **€0.432** | modelled | **18** |
| Converter · whole resource · up to 120k characters | 0 | – | €1.188 | **€1.188** | modelled | **48** |
| Converter · whole resource · up to 250k characters | 0 | – | €1.905 | **€1.905** | modelled | **77** |
| Design mode: element edit | 0 | – | €0.067 | **€0.067** | modelled | **3** |
| Design mode: new design | 0 | – | €0.151 | **€0.151** | modelled | **7** |
| Handling Tuner | 0 | – | €0.058 | **€0.058** | modelled | **3** |

0 of 19 actions are priced from measured runs; the rest from the model.
A fix, a conversion and a build in parts are QUOTES: the run is charged what it really cost plus 10% for the runs that fail and are charged nothing, never more than the quote.
A size bracket is never priced below a smaller one, nor a screenshot build below its tier's build.
