## 2026-12-09 — GRANADA: Windows 3.0.238 process-tree publication gate

**62% → 62% (5/8).** [#34](https://github.com/michels-lab/michel-s-life-releases/pull/34) draft `19428f418a13560d76d2b213ed43054af472fca1` reconciled with governance-only main `66508e60b8c05886909bbbb941943840bbfb95b3`. Version-specific publication and independent public verifier now require exactly one successful completed native PowerShell process-tree regression step for 3.0.238. Seven negative cases cover absent inventory, missing, skipped, failed, incomplete, duplicate and unrelated step; older 3.0.236/237 retain their exact contracts. [Preflight 48367765930](https://github.com/michels-lab/michel-s-life-releases/actions/runs/48367765930) and [independent stable verifier 48367765973](https://github.com/michels-lab/michel-s-life-releases/actions/runs/48367765973) SUCCESS on exact candidate; does not certify new source runtime. Source [#259](https://github.com/michels-lab/michel-s-life/pull/259) `235a35cd`, [native run 48367212059](https://github.com/michels-lab/michel-s-life/actions/runs/48367212059) pending. No merge, intent, publication or feed change. Official Windows v3.0.237 and paired Android v0.2.24 preserved. Prior File Steward proof remains historical; physical acceptance and fresh paired APK signature/bytes check pending.

# Michel's Life Releases — distribución

**62% (5/8 hitos)** · 2026-12-09. Baseline of the distribution repository, distinct from app progress 53% (8/15).

Finite distribution acceptance route: official Windows v3.0.237 and preserved paired Android Direct v0.2.24, distinct from application development; exact provenance, independent delivery, owner/device acceptance and HEAD audit.

| Hito | Estado | Evidencia / límite |
| --- | --- | --- |
| D01 Validación de autorización, provenance y artefactos exactos Windows | Verificado | Publisher job 148230259302: isolated intent, exact source, installed visual/upgrade and package checks. [evidencia 1](https://github.com/michels-lab/michel-s-life-releases/actions/runs/48283013829) |
| D02 Publicación estable Windows separada | Verificado | 2026-12-09T10:38:31Z; 9 public assets; neither draft nor prerelease. [evidencia 1](https://github.com/michels-lab/michel-s-life-releases/releases/tag/v3.0.237) |
| D03 Descarga y verificación independiente del Windows estable | Verificado | Job 148231079093: VERIFIED_WINDOWS_STABLE v3.0.237; nine downloaded hashes, exact source/native/upgrade. [evidencia 1](https://github.com/michels-lab/michel-s-life-releases/actions/runs/48283245124) |
| D04 Conservación del canal Android Direct pareado | Verificado | 13 public assets; latest unchanged confirmed by independent Windows verifier and live API. [evidencia 1](https://github.com/michels-lab/michel-s-life-releases/releases/tag/v3.0.235-android-v0.2.24) · [evidencia 2](https://github.com/michels-lab/michel-s-life-releases/actions/runs/48283245124) |
| D05 Reverificación independiente de la APK pareada, firma y descarga exactas | Pendiente | Current read verified metadata and Windows/paired-channel preservation, not fresh independent Android binary/signature verification.  |
| D06 Actualización/instalación Windows en equipo real del propietario | Pendiente | Hosted synthetic upgrade is not physical owner acceptance.  |
| D07 Instalación/actualización Android Direct en dispositivo real | Pendiente | Android development remains suspended; preserve existing stable and do not dispatch new Android work.  |
| D08 Atestación File Steward de HEAD de distribución verificada externamente | Verificado | Independent API verification: run 48366048590 attempt 1 SUCCESS, audited c5c8d9c6603b063d13b83c9c38044149747ffe86, observed 17a788fc39a4012b5e83b1e6e97934ee22eea7d4, fingerprint equal, 81 tracked / 77 classified / 4 excluded; exact forward compare only five generated outputs. REPORT_ONLY_DRIFT_VERIFIED at observation, not future HEAD or product acceptance. [Run](https://github.com/michels-lab/michel-s-life-releases/actions/runs/48366048590) · [Proof](https://github.com/michels-lab/michel-s-life-releases/blob/17a788fc39a4012b5e83b1e6e97934ee22eea7d4/reports/file-governance/AUDIT_PROOF.json) |

No new release, Android work or physical acceptance. Existing PR #34 remains separate. See [RELEASE_AUDIT_LOG](../RELEASE_AUDIT_LOG.md).
