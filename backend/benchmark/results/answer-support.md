# Answer Support Evaluation: answer-support

Generated 2026-12-08T06:38:32+00:00 from `python -m backend.benchmark.answers --label answer-support`.
Corpus `exact-citation-v1`; claims reviewed 2026-12-08.
Answer model `gpt-6-luna` (reasoning `low`), support check `gpt-5.6-luna` (reasoning `none`), embeddings `text-embedding-3-small`.

## Citation Lookups

Each labeled statute provision requested by citation alone, with the query embedding and answer model blocked.

| Metric | Value |
| --- | --- |
| Citations requested | 35 |
| Passed | 35/35 |
| Current provisions resolved with every labeled quote and a publisher link | 33/33 |

| Question | Citation | Expected | Result | Resolved as | Publisher link |
| --- | --- | --- | --- | --- | --- |
| `wi-owi-346.63-1` | Wis. Stat. § 346.63(1) | text | pass | Wis. Stat. § 346.63(1) | [link](https://docs.legis.wisconsin.gov/document/statutes/346.63(1)) |
| `wi-homicide-940.01-1a` | Wis. Stat. § 940.01(1)(a) | text | pass | Wis. Stat. § 940.01(1)(a) | [link](https://docs.legis.wisconsin.gov/document/statutes/940.01(1)(a)) |
| `wi-theft-943.20-1a` | Wis. Stat. § 943.20(1)(a) | text | pass | Wis. Stat. § 943.20(1)(a) | [link](https://docs.legis.wisconsin.gov/document/statutes/943.20(1)(a)) |
| `wi-stop-968.24` | Wis. Stat. § 968.24 | text | pass | Wis. Stat. § 968.24 | [link](https://docs.legis.wisconsin.gov/document/statutes/968.24) |
| `wi-parties-939.05` | Wis. Stat. § 939.05(1) | text | pass | Wis. Stat. § 939.05(1) | [link](https://docs.legis.wisconsin.gov/document/statutes/939.05(1)) |
| `wi-stop-conceptual` | Wis. Stat. § 968.24 | text | pass | Wis. Stat. § 968.24 | [link](https://docs.legis.wisconsin.gov/document/statutes/968.24) |
| `wi-parties-conceptual` | Wis. Stat. § 939.05(1) | text | pass | Wis. Stat. § 939.05(1) | [link](https://docs.legis.wisconsin.gov/document/statutes/939.05(1)) |
| `wi-underage-owi-conceptual` | Wis. Stat. § 346.63(2m) | text | pass | Wis. Stat. § 346.63(2m) | [link](https://docs.legis.wisconsin.gov/document/statutes/346.63(2m)) |
| `wi-cdl-owi-conceptual` | Wis. Stat. § 346.63(5)(a) | text | pass | Wis. Stat. § 346.63(5)(a) | [link](https://docs.legis.wisconsin.gov/document/statutes/346.63(5)(a)) |
| `mn-dwi-169a.20` | Minn. Stat. § 169A.20, subd. 1 | text | pass | Minn. Stat. § 169A.20, subd. 1 | [link](https://www.revisor.mn.gov/statutes/cite/169A.20#stat.169A.20.1) |
| `mn-dwi-commercial` | Minn. Stat. § 169A.20, subd. 1(6) | text | pass | Minn. Stat. § 169A.20, subd. 1(6) | [link](https://www.revisor.mn.gov/statutes/cite/169A.20#stat.169A.20.1) |
| `mn-dwi-first-degree` | Minn. Stat. § 169A.24, subd. 1(1) | text | pass | Minn. Stat. § 169A.24, subd. 1(1) | [link](https://www.revisor.mn.gov/statutes/cite/169A.24#stat.169A.24.1) |
| `mn-murder-first-degree` | Minn. Stat. § 609.185(a)(1) | text | pass | Minn. Stat. § 609.185(a)(1) | [link](https://www.revisor.mn.gov/statutes/cite/609.185) |
| `mn-theft-acts` | Minn. Stat. § 609.52, subd. 2(a)(1) | text | pass | Minn. Stat. § 609.52, subd. 2(a)(1) | [link](https://www.revisor.mn.gov/statutes/cite/609.52#stat.609.52.2) |
| `ia-owi-321j.2` | Iowa Code § 321J.2(1) | text | pass | Iowa Code § 321J.2(1) | [link](https://www.legis.iowa.gov/docs/code/321J.2.pdf) |
| `ia-owi-third-offense` | Iowa Code § 321J.2(2)(c) | text | pass | Iowa Code § 321J.2(2)(c) | [link](https://www.legis.iowa.gov/docs/code/321J.2.pdf) |
| `ia-murder-first-degree` | Iowa Code § 707.2(1)(a) | text | pass | Iowa Code § 707.2(1)(a) | [link](https://www.legis.iowa.gov/docs/code/707.2.pdf) |
| `ia-theft-defined` | Iowa Code § 714.1(1) | text | pass | Iowa Code § 714.1(1) | [link](https://www.legis.iowa.gov/docs/code/714.1.pdf) |
| `wi-battery-substantial-current` | Wis. Stat. § 940.60(2) | text | pass | Wis. Stat. § 940.60(2) | [link](https://docs.legis.wisconsin.gov/document/statutes/940.60(2)) |
| `wi-battery-substantial-current` | Wis. Stat. § 940.60 (introduction) | text | pass | Wis. Stat. § 940.60 | [link](https://docs.legis.wisconsin.gov/document/statutes/940.60) |
| `wi-battery-simple-2023` | Wis. Stat. § 940.19(1) (2021-22) | insufficient | pass | - | - |
| `wi-elder-battery-current` | Wis. Stat. § 940.66(2)(b) | text | pass | Wis. Stat. § 940.66(2)(b) | [link](https://docs.legis.wisconsin.gov/document/statutes/940.66(2)(b)) |
| `wi-elder-battery-2023` | Wis. Stat. § 940.198 (2021-22) | insufficient | pass | - | - |
| `mn-dwi-subd-1a-repealed` | Minn. Stat. § 169A.20, subd. 1a (repealed) | text | pass | Minn. Stat. § 169A.20, subd. 1a | [link](https://www.revisor.mn.gov/statutes/cite/169A.20#stat.169A.20.1a) |
| `wi-owi-thc-prescription` | Wis. Stat. § 346.63(1)(am) | text | pass | Wis. Stat. § 346.63(1)(am) | [link](https://docs.legis.wisconsin.gov/document/statutes/346.63(1)(am)) |
| `wi-owi-thc-prescription` | Wis. Stat. § 346.63(1)(d) | text | pass | Wis. Stat. § 346.63(1)(d) | [link](https://docs.legis.wisconsin.gov/document/statutes/346.63(1)(d)) |
| `wi-homicide-mitigation` | Wis. Stat. § 940.01(1)(a) | text | pass | Wis. Stat. § 940.01(1)(a) | [link](https://docs.legis.wisconsin.gov/document/statutes/940.01(1)(a)) |
| `wi-homicide-mitigation` | Wis. Stat. § 940.01(2) | text | pass | Wis. Stat. § 940.01(2) | [link](https://docs.legis.wisconsin.gov/document/statutes/940.01(2)) |
| `wi-domestic-abuse-arrest` | Wis. Stat. § 968.075(2)(a) | text | pass | Wis. Stat. § 968.075(2)(a) | [link](https://docs.legis.wisconsin.gov/document/statutes/968.075(2)(a)) |
| `wi-domestic-abuse-arrest` | Wis. Stat. § 968.075(2)(am) | text | pass | Wis. Stat. § 968.075(2)(am) | [link](https://docs.legis.wisconsin.gov/document/statutes/968.075(2)(am)) |
| `wi-self-defense-provocation` | Wis. Stat. § 939.48(2)(a) | text | pass | Wis. Stat. § 939.48(2)(a) | [link](https://docs.legis.wisconsin.gov/document/statutes/939.48(2)(a)) |
| `wi-self-defense-provocation` | Wis. Stat. § 939.48(2)(a) (imminent danger exception) | text | pass | Wis. Stat. § 939.48(2)(a) | [link](https://docs.legis.wisconsin.gov/document/statutes/939.48(2)(a)) |
| `wi-self-defense-provocation` | Wis. Stat. § 939.48(2)(b) | text | pass | Wis. Stat. § 939.48(2)(b) | [link](https://docs.legis.wisconsin.gov/document/statutes/939.48(2)(b)) |
| `ia-owi-prescription` | Iowa Code § 321J.2(1)(a) | text | pass | Iowa Code § 321J.2(1)(a) | [link](https://www.legis.iowa.gov/docs/code/321J.2.pdf) |
| `ia-owi-prescription` | Iowa Code § 321J.2(11)(a) | text | pass | Iowa Code § 321J.2(11)(a) | [link](https://www.legis.iowa.gov/docs/code/321J.2.pdf) |

## Support Check Calibration

The support check against the manually reviewed claims in `answer_support.json`.

| Metric | Value |
| --- | --- |
| Reviewed claims | 23 |
| Agreement with reviewers | 100.0% |
| Unsupported claims caught (recall) | 100.0% |
| Flags that reviewers agree with (precision) | 100.0% |
| Unreadable verdicts | 0 |

## Generated Answers

| Metric | Value |
| --- | --- |
| Questions (errors) | 14 (0) |
| Answerable questions answered | 100.0% |
| Answerable questions marked fully supported | 100.0% |
| Paragraphs whose cited excerpts support them | 58.3% of 12 |
| Answers with every paragraph supported | 50.0% |
| Unanswerable questions reported as insufficient evidence | 100.0% |

| Question | Category | Evidence status | Paragraphs supported |
| --- | --- | --- | --- |
| `wi-owi-346.63-1` | exact_lookup | supported | 1/1 |
| `wi-homicide-940.01-1a` | exact_lookup | supported | 1/1 |
| `wi-stop-968.24` | exact_lookup | supported | 2/2 |
| `wi-parties-conceptual` | conceptual | supported | 0/1 |
| `wi-cdl-owi-conceptual` | conceptual | supported | 0/1 |
| `mn-dwi-commercial` | cross_state | supported | 1/1 |
| `ia-owi-third-offense` | cross_state | supported | 1/1 |
| `wi-owi-thc-prescription` | exception | supported | 0/1 |
| `wi-homicide-mitigation` | exception | supported | 1/2 |
| `wi-battery-substantial-current` | amended | supported | 0/1 |
| `wi-941.20-absent` | unanswerable | insufficient | 0/0 |
| `wi-fishing-license-absent` | unanswerable | insufficient | 0/0 |
| `mn-burglary-absent` | unanswerable | insufficient | 0/0 |
| `il-aggravated-dui-absent` | unanswerable | insufficient | 0/0 |

### Paragraphs the check did not find supported

- `wi-parties-conceptual` (unsupported): Yes. Wisconsin law allows a person who did not directly commit a crime to be charged with and convicted of it if they were concerned in its commission—for example, by intentionally aiding and abetting, or by conspiring to commit it or advising, hiring, counseling, or otherwise procuring another to do it. A conspirator may also be responsible for another crime committed in pursuance of the intended crime if, under the circumstances, it was a natural and probable consequence, subject to the statute’s withdrawal qualification.
  - Cited: "939.05 Parties to crime. (1) Whoever is concerned in the commission of a crime is a principal and may be charged with and convicted of the commission of the crime although the per- son did not directly commit it and although the person who di- rectly committed it has not been convicted or has been c"
- `wi-cdl-owi-conceptual` (unsupported): Yes. Wisconsin law prohibits driving or operating a commercial motor vehicle with an alcohol concentration of 0.04 or more but less than 0.08, so a commercial truck driver at 0.05 violates that prohibition.
  - Cited: "commercial motor vehicle while the person has an alcohol concentration of 0.04 or more but less than 0.08. (b) A person may be charged with and a prosecutor may pro- ceed upon"
- `wi-owi-thc-prescription` (unsupported): No. Wisconsin’s per se rule under Wis. Stat. § 346.63(1)(am) applies to a detectable amount of a restricted controlled substance in the blood, and the supplied passage identifies THC as covered by that rule. But it does not establish that every detectable amount of THC is prohibited; it describes the rule as applying to a “restricted” controlled substance and does not specify the statutory qualifications or exceptions.
  - Cited: "The per se ban on driving or operating a motor vehicle with a detectable amount of a restricted controlled substance in one’s blood under sub. (1) (am) bears a rea- sonable and rational relationship to the goal of regulating the safety of roadways and is not fundamentally unfair such that there is a"
- `wi-homicide-mitigation` (unsupported): The offense is mitigated to second-degree intentional homicide if an affirmative defense is established based on adequate provocation, unnecessary defensive force, prevention of a felony, or coercion or necessity. For these mitigating defenses, once trial evidence places the defense in issue, the state must prove beyond a reasonable doubt that its facts did not exist to sustain a first-degree conviction; the second-degree statute provides that the offense applies when the state fails that burden or concedes it cannot meet it.
  - Cited: "The following are affir- mative defenses to prosecution under this section which mitigate the offense to 2nd-degree intentional homicide under s. 940.05: (a) Adequate provocation. Death was caused under the influ- ence of adequate provocation as defined in s. 939.44. (b) Unnecessary defensive force."
- `wi-battery-substantial-current` (unsupported): Intentionally causing substantial bodily harm to another person is substantial battery, a Class I felony. The statute requires an act done with intent to cause bodily harm; the general battery provision also requires that the harmed person did not consent.
  - Cited: "Whoever causes bodily harm to another by an act done with intent to cause bodily harm to that person or an- other without the consent of the person so harmed is guilty of a Class A misdemeanor. (2) SUBSTANTIAL BATTERY. Whoever causes substantial bodily harm to another by an act done with intent to c"
