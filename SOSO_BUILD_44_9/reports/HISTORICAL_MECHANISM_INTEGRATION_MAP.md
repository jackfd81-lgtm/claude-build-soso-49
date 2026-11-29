# Historical Mechanism Integration Map — Build 44.9

| Mechanism | Target Module | Native Runtime / CLI Hook | Verification Tests |
|---|---|---|---|
| Reconciled 98-slot functional census | `build040_runtime/cognitive_profile.py` | `ProductionRuntime.functional_census()`, CLI `census` | `TestFunctionalIdentityReconciliation` |
| `cognitive-profile/1.0`, `graph-revision/1.0`, Architecture B overlays (`L05->U11`, `L18->U13`, `L31->U16`, `L33->U32`, `L34->U33`, `L36<->U36`) | `build040_runtime/cognitive_profile.py` | `ProductionRuntime.validate_and_activate_profile()`, CLI `profile-validate` | `TestCognitiveProfileAndGraphRevision` |
| `selector-config/1.0` & 5-stage `L33->U32->U13` memory selection | `build040_runtime/selector_config.py` | `ProductionRuntime.run_memory_selector()`, CLI `selector-run` | `TestSelectorConfigAndMemoryPipeline` |
| Procedural learning (`RealCog`/`EXP-005`/`MAC-002`) & 6-condition ablation | `build040_runtime/procedural_learning.py` | `ProductionRuntime.run_procedural_ablation()`, CLI `learn-ablation` | `TestProceduralLearningAndAblations` |
| Opposition & conditional cooperation (`TMSG`, `PGB-CAP`, `BOHM-DRC`) | `build040_runtime/opposition_engine.py` | `ProductionRuntime.run_opposition_check()`, CLI `opposition-run` | `TestOppositionAndConditionalCooperation` |
| Recovered GTML v0.2 kernel, `gtml_grammar.py` fixes, & semantic conservation | `realcog/gtml_kernel/` + `build040_runtime/gtml_integration.py` | `ProductionRuntime.run_gtml_check()`, CLI `gtml-check` | `TestGTMLSemanticIntegration` |
| Resumption budget vs elapsed-time `EXPIRED` distinction | `build040_runtime/investigation.py` | `termination_reason="resumption_budget_exhausted"`, `elapsed_time_expired=False` | Existing + new regression suite |
