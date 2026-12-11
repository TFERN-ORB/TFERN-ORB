# Phase 3 coverage: target employers (2026-12-11)

The list was rebuilt on 2026-12-11 for Tom's priorities: payments and fintech first, companies of
10-1000 staff, no giants and no big or Indian consultancies (`config/excluded_employers.yaml`).
Headcounts in `config/target_brands.yaml` are approximate, from memory.

## How each employer's board was found
1. `devops-radar discover` guessed board names on Greenhouse, Lever, Ashby, SmartRecruiters and Workable.
   Every hit was checked by hand against the sample roles; hits that belong to a different company
   are listed at the top of `target_brands.yaml` and not used.
2. `devops-radar ats-detect` read each careers page (homepages in `config/careers_urls.yaml`, entered by hand,
   no SerpApi searches spent) and fingerprinted the job system.

## Result

| | Employers |
|---|---:|
| Connected (board the radar reads) | 56 |
| Job system found, no reader (BambooHR, HiBob, Eploy, Phenom, Pinpoint, Dayforce, iCIMS) | 11 |
| Not found (own site, LinkedIn only, or not detected) | 55 |
| **Total** | **122** |

## First real collection (dry run, 2026-12-11)

`run-daily --dry-run --force` into a throwaway database: 49 boards read, 1,462 postings, **24** in the
DevOps job family in London or UK-remote, **2 qualify** (both Ensono). Workday boards (IG, CMC Markets,
Lloyd's of London, M&G, abrdn, FCA, Ordnance Survey) all answered 429 Too Many Requests, and Man Group's
EU Greenhouse board failed through the proxy; they are retried on every run.

**Finding:** the fintech and payments employers' platform roles are almost all AWS or GCP (GoCardless,
Zopa, Thought Machine, Seccl, ManyPets, Checkout.com "genuinely multi-cloud"). Today none of them names AKS.
The priorities and the AKS rule rarely overlap; see the open question in CLAUDE.md.

| Employer | Role | Verdict |
|---|---|---|
| Bank of England | [Senior DevOps Engineer in FINANCIAL SYSTEMS SOLUTIONS (FSS)](https://eoff.fa.em1.ukg.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/2790) | no AKS in the description |
| Bank of England | [Senior Platform Engineer (Specialist) in INNOVATION & ENGINEERING](https://eoff.fa.em1.ukg.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/3007) | no AKS in the description |
| Bank of England | [Lead Platform Engineer (Specialist) in INNOVATION & ENGINEERING](https://eoff.fa.em1.ukg.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1001/job/2962) | no AKS in the description |
| Checkout.com | [Senior Cloud Engineer I](https://jobs.ashbyhq.com/checkout.com/6beb0972-d958-4418-80fb-a7afe5a05fd0) | multi-cloud role: 'We are genuinely multi-cloud, and we are looking for a Senior |
| Duco | [Senior Application Security Engineer - Product Security & DevSecOps](https://job-boards.eu.greenhouse.io/duco/jobs/5020137101) | no AKS in the description |
| Duco | [Senior Application Security Engineer - Product Security & DevSecOps](https://job-boards.eu.greenhouse.io/duco/jobs/5020136101) | no AKS in the description |
| Ensono | [Cloud Platform Engineer (AWS)](https://ensono.com/company/careers/jobs-board/?gh_jid=4707967005) | no AKS in the description |
| Ensono | [Manager, AI Ops & Platform Engineering](https://ensono.com/company/careers/jobs-board/?gh_jid=4761224005) | **qualifies** |
| Ensono | [Platform Engineer, Agentic AI](https://ensono.com/company/careers/jobs-board/?gh_jid=4761232005) | no AKS in the description |
| Ensono | [Platform Engineer, AI Ops](https://ensono.com/company/careers/jobs-board/?gh_jid=4761230005) | **qualifies** |
| GoCardless | [Senior Site Reliability Engineer (Database Focus)](https://job-boards.greenhouse.io/gocardless/jobs/8385166) | no AKS in the description |
| GoCardless | [Senior Site Reliability Engineer (Database Focus)](https://job-boards.greenhouse.io/gocardless/jobs/7996584) | no AKS in the description |
| GoCardless | [Senior Site Reliability Engineer (Database Focus)](https://job-boards.greenhouse.io/gocardless/jobs/8385160) | no AKS in the description |
| Hargreaves Lansdown | [Senior Platform Engineer](https://jobs.ashbyhq.com/hargreaves-lansdown/d2158538-c43d-435e-986f-e53349599a24) | no AKS in the description |
| IRIS Software Group | [Salesforce Platform Architect](https://jobs.ashbyhq.com/irissoftwaregroup/d16bb6a5-17a8-4571-bda8-428344efae4a) | title: 'salesforce' |
| ManyPets | [Platform Engineer](https://many-group.com/careers/opportunities/6252484004?gh_jid=6252484004) | no AKS in the description |
| Seccl | [Cloud platform engineer](https://jobs.ashbyhq.com/seccl/34d2433b-c83a-4f4e-b405-a5486cb209f2) | no AKS in the description |
| Thought Machine | [Senior Site Reliability Engineer](https://jobs.ashbyhq.com/thought-machine/fffce451-963b-456d-ac4b-ca23242e5fd6) | no AKS in the description |
| Version 1 | [Senior AWS DevOps & Infrastructure Consultant- SC Cleared- Inside IR35 Contract](https://jobs.smartrecruiters.com/Version1/744000166695411-senior-aws-devops-infrastructure-consultant-sc-cleared-inside-ir35-contract) | no AKS in the description |
| Version 1 | [Azure DevOps Engineer - Microsoft Power Platform](https://jobs.smartrecruiters.com/Version1/744000165767727-azure-devops-engineer-microsoft-power-platform) | no AKS in the description |
| Version 1 | [Senior AWS DevOps Engineer - SC Cleared](https://jobs.smartrecruiters.com/Version1/744000162766213-senior-aws-devops-engineer-sc-cleared) | no AKS in the description |
| Zopa | [Senior Platform Engineer - Cloud Infrastructure](https://jobs.lever.co/zopa/33ed6dc4-4578-4737-8409-d843e7847aad) | no AKS in the description |
| Zopa | [Senior Platform Engineer - DevX](https://jobs.lever.co/zopa/fa7fb06e-39e3-4327-a4e1-1a3cd537f1aa) | no AKS in the description |
| iwoca | [Senior Platform Engineer - Developer Experience](https://jobs.ashbyhq.com/iwoca.co.uk/abcd8f09-934a-4641-a57f-872c363223fd) | no AKS in the description |

## Employers by status

- **ClearBank** (payments, ~500 staff): connected: ashby/clearbank
- **Modulr** (payments, ~400 staff): unknown
- **Banking Circle** (payments, ~700 staff): unknown
- **Paysend** (payments, ~600 staff): unknown
- **Volt** (payments, ~200 staff): unknown
- **Yapily** (payments, ~200 staff): connected: workable/yapily
- **TrueLayer** (payments, ~400 staff): connected: ashby/truelayer
- **Token.io** (payments, ~150 staff): bamboohr, no reader
- **Ecommpay** (payments, ~500 staff): unknown
- **PPRO** (payments, ~500 staff): connected: ashby/ppro
- **Dojo** (payments, ~1000 staff): connected: greenhouse/dojo
- **Railsr** (payments, ~200 staff): bamboohr, no reader
- **Thredd** (payments, ~450 staff): unknown
- **Vitesse** (payments, ~200 staff): connected: ashby/vitesse
- **CAB Payments** (payments, ~450 staff): unknown
- **Equals** (payments, ~400 staff): unknown
- **Cashflows** (payments, ~200 staff): unknown
- **Paymentology** (payments, ~300 staff): connected: ashby/paymentology
- **Ryft** (payments, ~50 staff): unknown
- **Banked** (payments, ~100 staff): unknown
- **GoCardless** (payments, ~800 staff): connected: greenhouse/gocardless
- **Clear Junction** (payments, ~350 staff): unknown
- **Ebury** (payments, ~1600 staff): connected: greenhouse/ebury
- **Paysafe** (payments, ~3000 staff): hibob, no reader
- **Checkout.com** (payments, ~2000 staff): connected: ashby/checkout.com
- **Teya** (payments, ~1500 staff): connected: ashby/teya
- **Allica Bank** (fintech, ~600 staff): connected: ashby/allica-bank
- **Atom bank** (fintech, ~500 staff): unknown
- **Kroo** (fintech, ~250 staff): connected: workable/kroo
- **Moneybox** (fintech, ~400 staff): connected: ashby/moneybox
- **Chip** (fintech, ~150 staff): unknown
- **Zilch** (fintech, ~500 staff): connected: ashby/zilch
- **Flagstone** (fintech, ~300 staff): connected: ashby/flagstone
- **Smart Pension** (fintech, ~600 staff): unknown
- **PensionBee** (fintech, ~200 staff): connected: teamtailor
- **Lendable** (fintech, ~500 staff): unknown
- **Curve** (fintech, ~200 staff): unknown
- **iwoca** (fintech, ~600 staff): connected: ashby/iwoca.co.uk
- **Funding Circle** (fintech, ~700 staff): connected: ashby/fundingcircle
- **Zopa** (fintech, ~900 staff): connected: lever/zopa
- **OakNorth** (fintech, ~1000 staff): connected: ashby/oaknorth
- **Monument** (fintech, ~200 staff): hibob, no reader
- **The Bank of London** (fintech, ~200 staff): unknown
- **10x Banking** (fintech, ~700 staff): connected: workable/10xbanking
- **Thought Machine** (fintech, ~600 staff): connected: ashby/thought-machine
- **Griffin** (fintech, ~100 staff): connected: ashby/griffin
- **Bud Financial** (fintech, ~100 staff): connected: workable/thisisbud1
- **Codat** (fintech, ~300 staff): connected: ashby/codat
- **Calastone** (fintech, ~400 staff): unknown
- **Duco** (fintech, ~300 staff): connected: greenhouse/duco
- **FINBOURNE** (fintech, ~300 staff): unknown
- **LMAX Group** (fintech, ~600 staff): unknown
- **Baton Systems** (fintech, ~150 staff): unknown
- **Kaizen Reporting** (fintech, ~250 staff): unknown
- **Seccl** (fintech, ~200 staff): connected: ashby/seccl
- **WealthKernel** (fintech, ~80 staff): unknown
- **Nucleus Financial** (fintech, ~500 staff): unknown
- **Wealthify** (fintech, ~150 staff): unknown
- **Moneyfarm** (fintech, ~300 staff): unknown
- **Freetrade** (fintech, ~250 staff): connected: ashby/freetrade
- **Trading 212** (fintech, ~600 staff): connected: ashby/trading212
- **Capital.com** (fintech, ~1000 staff): connected: lever/capital
- **Marshmallow** (fintech, ~500 staff): connected: ashby/marshmallow
- **Zego** (fintech, ~300 staff): connected: ashby/zego
- **Cytora** (fintech, ~150 staff): connected: ashby/cytora.com
- **Superscript** (fintech, ~100 staff): connected: teamtailor
- **ManyPets** (fintech, ~400 staff): connected: greenhouse/manygroup
- **Tide** (fintech, ~2000 staff): connected: greenhouse/tide
- **Starling Bank** (fintech, ~3000 staff): unknown
- **CMC Markets** (fintech, ~1100 staff): connected: workday (failed this run)
- **IG Group** (fintech, ~2800 staff): connected: workday (failed this run)
- **Hargreaves Lansdown** (fintech, ~2000 staff): connected: ashby/hargreaves-lansdown
- **Man Group** (financial_services, ~1800 staff): connected: greenhouse_eu/mangroup (failed this run)
- **Marshall Wace** (financial_services, ~900 staff): connected: greenhouse/marshallwace
- **Rathbones** (financial_services, ~3500 staff): unknown
- **Hiscox** (financial_services, ~3000 staff): unknown
- **Beazley** (financial_services, ~2500 staff): unknown
- **Lloyd's of London** (financial_services, ~1300 staff): connected: workday (failed this run)
- **Coventry Building Society** (financial_services, ~3500 staff): unknown
- **Schroders** (financial_services, ~6000 staff): connected: oracle
- **M&G** (financial_services, ~6000 staff): connected: workday (failed this run)
- **abrdn** (financial_services, ~4500 staff): connected: workday (failed this run)
- **Phoenix Group** (financial_services, ~7000 staff): connected: oracle
- **Investec** (financial_services, ~8000 staff): unknown
- **Cloud Direct** (microsoft_partner, ~250 staff): unknown
- **Transparity** (microsoft_partner, ~300 staff): unknown
- **Coeo** (microsoft_partner, ~150 staff): unknown
- **Synextra** (microsoft_partner, ~60 staff): unknown
- **Ultima** (microsoft_partner, ~400 staff): unknown
- **ANS** (microsoft_partner, ~800 staff): unknown
- **Content+Cloud** (microsoft_partner, ~500 staff): unknown
- **Nasstar** (microsoft_partner, ~1000 staff): pinpoint, no reader
- **Quorum Cyber** (microsoft_partner, ~400 staff): unknown
- **Advania** (microsoft_partner, ~1500 staff): unknown
- **Bytes** (microsoft_partner, ~1100 staff): dayforce, no reader
- **Softcat** (microsoft_partner, ~2500 staff): unknown
- **Crayon** (microsoft_partner, ~4000 staff): unknown
- **Appvia** (consultancy, ~50 staff): unknown
- **LiveWyer** (consultancy, ~30 staff): unknown
- **Mesh-AI** (consultancy, ~200 staff): unknown
- **Ten10** (consultancy, ~500 staff): unknown
- **Answer Digital** (consultancy, ~300 staff): connected: teamtailor
- **Hippo Digital** (consultancy, ~400 staff): eploy, no reader
- **Equal Experts** (consultancy, ~1000 staff): connected: greenhouse/equalexperts
- **Kubrick** (consultancy, ~500 staff): connected: teamtailor
- **Version 1** (consultancy, ~3500 staff): connected: smartrecruiters/Version1
- **Kainos** (consultancy, ~3000 staff): phenom, no reader
- **Ensono** (consultancy, ~3000 staff): connected: greenhouse/ensono
- **BJSS** (consultancy, ~2700 staff): unknown
- **Bank of England** (public_sector, ~4500 staff): connected: oracle
- **Financial Conduct Authority** (public_sector, ~4500 staff): connected: workday (failed this run)
- **Ordnance Survey** (public_sector, ~1300 staff): connected: workday (failed this run)
- **Met Office** (public_sector, ~2300 staff): unknown
- **Elexon** (energy, ~400 staff): unknown
- **Kraken** (energy, ~1500 staff): unknown
- **Huma** (health, ~300 staff): unknown
- **Cera** (health, ~1000 staff): unknown
- **IRIS Software Group** (other, ~2500 staff): connected: ashby/irissoftwaregroup
- **The Access Group** (other, ~7000 staff): workday, site name not found, no reader
- **Advanced** (other, ~2500 staff): icims, no reader
- **Civica** (other, ~5000 staff): unknown
- **Zellis** (other, ~2000 staff): eploy, no reader
