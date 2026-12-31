# Evidence packs

Evidence packs hold the studies behind a protocol, so an application or an agent can show its sources. Five starter packs load by default.

They are short reading lists, not guidelines. All are `draft` until your clinicians review them, and assigning one creates no care.

## Ask for evidence

```bash
curl -s $API/tools/call -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"name": "fetch_evidence", "args": {"query": "SGLT2 inhibitor in kidney disease"}, "scope": "general"}'
```

```json
{"source": "pack_definitions",
 "results": [{
   "definition": "protocol:evidence_chronic_kidney_disease",
   "pico": {"population": "Adults with chronic kidney disease, with or without type 2 diabetes", "...": "..."},
   "evidence": [{
     "id": "pmid_32970396",
     "title": "Dapagliflozin in Patients with Chronic Kidney Disease (DAPA-CKD)",
     "source_type": "randomised_trial", "year": 2020,
     "url": "https://pubmed.ncbi.nlm.nih.gov/32970396/",
     "finding": "...", "note": "Stopped early for benefit. Industry funded."}]}]}
```

Agents use the same tool, and are told to name the source of anything they state.

## Starter packs

<!-- studies:start -->

### Hypertension

Pack `evidence_hypertension`.

| Study | Year | PubMed |
|---|---|---|
| A Randomized Trial of Intensive versus Standard Blood-Pressure Control (SPRINT) | 2015 | [26551272](https://pubmed.ncbi.nlm.nih.gov/26551272/) |
| Blood pressure lowering for prevention of cardiovascular disease and death: a systematic review and meta-analysis | 2016 | [26724178](https://pubmed.ncbi.nlm.nih.gov/26724178/) |
| Pharmacological blood pressure lowering for primary and secondary prevention of cardiovascular disease across different levels of blood pressure | 2021 | [33933205](https://pubmed.ncbi.nlm.nih.gov/33933205/) |
| A clinical trial of the effects of dietary patterns on blood pressure (DASH) | 1997 | [9099655](https://pubmed.ncbi.nlm.nih.gov/9099655/) |
| Efficacy of self-monitored blood pressure, with or without telemonitoring, for titration of antihypertensive medication (TASMINH4) | 2018 | [29499873](https://pubmed.ncbi.nlm.nih.gov/29499873/) |

### Type 2 diabetes

Pack `evidence_type_2_diabetes`.

| Study | Year | PubMed |
|---|---|---|
| Reduction in the incidence of type 2 diabetes with lifestyle intervention or metformin | 2002 | [11832527](https://pubmed.ncbi.nlm.nih.gov/11832527/) |
| Intensive blood-glucose control with sulphonylureas or insulin compared with conventional treatment (UKPDS 33) | 1998 | [9742976](https://pubmed.ncbi.nlm.nih.gov/9742976/) |
| Effect of intensive blood-glucose control with metformin on complications in overweight patients with type 2 diabetes (UKPDS 34) | 1998 | [9742977](https://pubmed.ncbi.nlm.nih.gov/9742977/) |
| Empagliflozin, Cardiovascular Outcomes, and Mortality in Type 2 Diabetes (EMPA-REG OUTCOME) | 2015 | [26378978](https://pubmed.ncbi.nlm.nih.gov/26378978/) |
| Liraglutide and Cardiovascular Outcomes in Type 2 Diabetes (LEADER) | 2016 | [27295427](https://pubmed.ncbi.nlm.nih.gov/27295427/) |

### Chronic kidney disease

Pack `evidence_chronic_kidney_disease`.

| Study | Year | PubMed |
|---|---|---|
| Effects of losartan on renal and cardiovascular outcomes in patients with type 2 diabetes and nephropathy (RENAAL) | 2001 | [11565518](https://pubmed.ncbi.nlm.nih.gov/11565518/) |
| Canagliflozin and Renal Outcomes in Type 2 Diabetes and Nephropathy (CREDENCE) | 2019 | [30990260](https://pubmed.ncbi.nlm.nih.gov/30990260/) |
| Dapagliflozin in Patients with Chronic Kidney Disease (DAPA-CKD) | 2020 | [32970396](https://pubmed.ncbi.nlm.nih.gov/32970396/) |
| Empagliflozin in Patients with Chronic Kidney Disease (EMPA-KIDNEY) | 2023 | [36331190](https://pubmed.ncbi.nlm.nih.gov/36331190/) |

### Heart failure

Pack `evidence_heart_failure`.

| Study | Year | PubMed |
|---|---|---|
| The effect of spironolactone on morbidity and mortality in patients with severe heart failure (RALES) | 1999 | [10471456](https://pubmed.ncbi.nlm.nih.gov/10471456/) |
| Angiotensin-neprilysin inhibition versus enalapril in heart failure (PARADIGM-HF) | 2014 | [25176015](https://pubmed.ncbi.nlm.nih.gov/25176015/) |
| Dapagliflozin in Patients with Heart Failure and Reduced Ejection Fraction (DAPA-HF) | 2019 | [31535829](https://pubmed.ncbi.nlm.nih.gov/31535829/) |
| Empagliflozin in Heart Failure with a Preserved Ejection Fraction (EMPEROR-Preserved) | 2021 | [34449189](https://pubmed.ncbi.nlm.nih.gov/34449189/) |

### Depression

Pack `evidence_depression`.

| Study | Year | PubMed |
|---|---|---|
| Comparative efficacy and acceptability of 21 antidepressant drugs for the acute treatment of adults with major depressive disorder | 2018 | [29477251](https://pubmed.ncbi.nlm.nih.gov/29477251/) |
| Collaborative care for depression and anxiety problems | 2012 | [23076925](https://pubmed.ncbi.nlm.nih.gov/23076925/) |

<!-- studies:end -->

## Choose what loads

`CLINESTRA_PACKS` lists every pack to load, so include `core` and leave out what you don't want:

```bash
CLINESTRA_PACKS=core,evidence_hypertension,evidence_type_2_diabetes,./my_htn_pack
```

## Combine protocols

Packs load side by side, and a patient can be assigned more than one protocol. Each assignment keeps its own version, and all of them share one record, timeline and care team.

Clinestra doesn't detect conflicts between protocols yet, such as two that adjust the same medicine. A clinician resolves those.

## Add your own evidence

Put `evidence` in the config of the protocol it supports:

```json
{"def_kind": "protocol", "key": "proto_htn", "version": 1, "name": "Hypertension",
 "config": {
   "pico": {"population": "Adults with raised blood pressure", "intervention": "...", "comparison": "...", "outcome": "..."},
   "evidence": [{"id": "pmid_26551272", "source_type": "randomised_trial", "year": 2015,
                 "title": "A Randomized Trial of Intensive versus Standard Blood-Pressure Control (SPRINT)",
                 "url": "https://pubmed.ncbi.nlm.nih.gov/26551272/", "finding": "...", "note": "..."}],
   "templates": [{"kind": "careplan", "definition_key": "hypertension_basic"}]}}
```

`id`, `title` and `source_type` are required before the protocol can be [published](https://github.com/augsidius/clinestra/blob/main/docs/safety_rules.md#publishing-clinical-content).

To search your own library instead, pass an [`EvidenceProvider`](https://github.com/augsidius/clinestra/blob/main/docs/providers.md#evidence). To use the Augsidius evidence base, connect the [Graphite API](https://github.com/augsidius/clinestra-agents/blob/main/docs/clinical_models.md).
