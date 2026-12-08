# Propofly: anesthetic-like perturbations of a whole-brain *Drosophila* spiking model

> **Status: Baseline reproduction complete (Gate 1 passed, 2026-12-08, commit `4eb0f6d`, tag `gate1-pass`); perturbation results pending.** **No perturbation findings are reported yet.** Any citation of this repository before a tagged results release refers to the plan and the baseline reproduction only.

## What this is
An analysis layer on top of the leaky integrate-and-fire (LIF) model of the adult *Drosophila* brain by Shiu et al. (2024), built from the FlyWire connectome. We apply perturbations that mimic broad classes of anesthetic mechanism and measure the effect on a behavioral readout: firing of the proboscis motor neuron MN9 in response to sugar-sensing neuron activation.

## What this is not
- Not a new simulator. The reference model is used unmodified, pinned as a git submodule.
- Not a pharmacological model of any specific drug. Perturbation "dose" is a dimensionless gain factor, not a concentration, and half-max values are not ED50 or MAC equivalents.
- Not a model of righting, locomotion, or consciousness. The model is brain-only (no ventral nerve cord or body), and the readout is a single feeding-related motor neuron.

## Motivation
Behavioral endpoints such as loss of righting reflex or immobility carry most of the evidential weight in anesthetic-mechanism research. Earlier work has driven region-level (mean-field) human brain models into anesthetic-like dynamics by modulating inhibitory gain (Luppi et al. 2022), but as far as we know, no one has perturbed a single-neuron-resolution connectome model and read out a behavioral output. This repository tests whether a connectivity-only model produces a graded, dose-dependent loss of a behavioral output under anesthetic-like perturbation. A failure to do so would also be informative.

## Plan and gates

| Stage | Content | Gate |
|---|---|---|
| 1. Baseline | Reproduce Shiu et al.'s sugar → MN9 result on FlyWire v630 (the version used in the paper) at 100 Hz and 200 Hz stimulation, compared against the authors' shipped reference outputs | **Gate 1:** MN9 rates match reference within statistical tolerance; stimulus delivery verified |
| 2. Minimal perturbation | One mechanism (inhibitory gain), one assay (MN9), dose sweep, dose–response fit, half-max (k₅₀) with bootstrap CI | **Go/no-go:** see criteria below |
| 3. Extensions (if GO) | GABA-only inhibitory gain; excitatory gain reduction; leak/resting-potential perturbation; washout/hysteresis; order of behavioral failure across circuits; v783 replication | — |

**Go/no-go criteria for Stage 2.** GO requires that (i) Gate 1 passed, (ii) all integrity tests pass, (iii) MN9 rate declines with dose and k₅₀ is bracketed by the tested range with an informative confidence interval, and (iv) the inhibitory-gain curve differs from a random-edge control. A flat, non-monotonic or non-specific result is reported as a negative result.

## Baseline reproduction (Gate 1, passed 2026-12-08)

Our runs of the unmodified reference model on FlyWire v630 (30 trials × 1 s per rate, seeds 20261201 + i) compared with Shiu et al.'s shipped reference outputs (30 trials each). Pass rule: |ours − reference| < 3 × Welch standard error of the difference.

| Readout | Stimulus | Ours (Hz) | Reference (Hz) | z |
|---|---|---|---|---|
| MN9 | 100 Hz | 68.57 ± 5.28 | 67.03 ± 6.60 | +0.98 |
| MN9 | 200 Hz | 93.30 ± 4.92 | 93.27 ± 3.15 | +0.03 |
| Sugar GRN (mean of 21) | 100 Hz | 99.08 | 98.98 | +0.20 |
| Sugar GRN (mean of 21) | 200 Hz | 196.63 | 196.75 | −0.20 |

MN9 values are mean ± SD across trials (population SD). The sugar neurons fire about 1–2% below the commanded rate in both our runs and the reference; a separate simulation of the sugar neurons with no synapses shows this comes from the 0.1 ms time step (input arriving during a spike step is lost), not from network inhibition.

![MN9 firing rate per trial, ours vs reference, at 100 Hz and 200 Hz sugar-neuron stimulation](results/baseline/gate1_mn9_per_trial.png)

Runs were produced from a clean, committed tree at commit `23a2b00`; all criteria, provenance and checksums are in [`results/baseline/gate1_report.md`](results/baseline/gate1_report.md).

## Perturbation design (Stage 2)

**Mechanism A: inhibitory gain (GABA-A-like, broadly).** Every synapse whose presynaptic neuron is classified as inhibitory has its weight multiplied by k:

  w′ᵢⱼ = k · wᵢⱼ for wᵢⱼ < 0; excitatory weights unchanged.

- k ∈ {1, 1.25, 1.5, 2, 3, 4, 6, 8}; 30 trials × 1 s per dose
- In Shiu et al.'s sign convention, "inhibitory" means presynaptic GABA **or glutamate** (glutamate is frequently inhibitory in *Drosophila* via GluCl). Mechanism A is therefore "inhibitory gain" rather than GABA-A potentiation specifically. A GABA-only variant using FlyWire neurotransmitter predictions (Eckstein et al. 2024) is planned as an extension.
- **Stimulus:** the 21 right-hemisphere sugar gustatory receptor neurons used by Shiu et al., Poisson-driven at 100 Hz. This rate leaves MN9 unsaturated (~67 Hz) at baseline.
- **Readout:** MN9 mean firing rate per trial (zero-filled), normalized to the k = 1 condition.
- **Fit:** four-parameter Hill function on log k; k₅₀ with bootstrap 95% CI over trials. k₅₀ is reported only if the tested range brackets it.

**Controls.** k = 1 identity (reproduces baseline); k < 1 direction check (disinhibition); random-edge control (the same number of edges scaled, chosen without regard to sign); stimulus-delivery check (sugar neurons fire at the commanded rate in every condition); neuron-order permutation invariance.

**Known modeling limitations.** Synapses are current-based (no reversal potentials, so no shunting inhibition). All synapses share one decay time constant, so the prolonged IPSC decay characteristic of GABA-A potentiators is not represented. Neurotransmitter identities, and hence signs, are predicted from EM rather than measured. In this LIF form, changing the membrane time constant also changes effective synaptic gain, which complicates the planned leak perturbation. The reference model's spike reset sets the synaptic conductance g to 0 on every spike, so any pending inhibition (or excitation) a neuron has received is erased when it fires; this may blunt the effect of increased inhibitory gain on neurons that are already firing.

## Data and code sources
- **Reference model:** Shiu et al. 2024, code at [philshiu/Drosophila_brain_model](https://github.com/philshiu/Drosophila_brain_model) (MIT), pinned at commit `91bdd1e`. Raw model outputs archived at doi:10.17617/3.CZODIW.
- **Connectome:** FlyWire, materialization v630 (as used by Shiu et al.); v783 for later replication. Connectivity and neuron tables as distributed in the reference repository.
- **Neurotransmitter predictions:** Eckstein et al. 2024 (used for signs in the reference model, and for the planned GABA-only extension).
- **Cell types:** Schlegel et al. 2024.

## Reproducing
Setup instructions arrive with the baseline-reproduction release. The repository uses a pinned conda environment and runs on a laptop CPU. A Colab notebook will be provided for readers. GPU acceleration is not used.

## Citations
1. Shiu PK, Sterne GR, Spiller N, et al. A *Drosophila* computational brain model reveals sensorimotor processing. *Nature*. 2024;634:210–219. doi:10.1038/s41586-024-07763-9
2. Dorkenwald S, Matsliah A, Sterling AR, et al. Neuronal wiring diagram of an adult brain. *Nature*. 2024;634:124–138. doi:10.1038/s41586-024-07558-y
3. Schlegel P, Yin Y, Bates AS, et al. Whole-brain annotation and multi-connectome cell typing of *Drosophila*. *Nature*. 2024;634:139–152. doi:10.1038/s41586-024-07686-5
4. Eckstein N, Bates AS, Champion A, et al. Neurotransmitter classification from electron microscopy images at synaptic sites in *Drosophila melanogaster*. *Cell*. 2024;187(10):2574–2594. doi:10.1016/j.cell.2024.03.016
5. Stimberg M, Brette R, Goodman DFM. Brian 2, an intuitive and efficient neural simulator. *eLife*. 2019;8:e47314. doi:10.7554/eLife.47314
6. Luppi AI, Mediano PAM, Rosas FE, et al. Whole-brain modelling identifies distinct but convergent paths to unconsciousness in anaesthesia and disorders of consciousness. *Commun Biol*. 2022;5:384. doi:10.1038/s42003-022-03330-y
7. Hemmings HC Jr, Riegelhaupt PM, Kelz MB, et al. Towards a comprehensive understanding of anesthetic mechanisms of action: a decade of discovery. *Trends Pharmacol Sci*. 2019;40(7):464–481. doi:10.1016/j.tips.2019.05.001

Please also follow FlyWire's citation guidance when using connectome-derived results.

## How to cite this repository
See `CITATION.cff`. A Zenodo DOI will be added on the first release.

## Author
Adam Kidd, MD, Department of Anesthesiology, Ochsner Clinic Foundation, New Orleans, LA.

## License
Code: MIT. The reference model and connectome data remain under their original licenses and terms.
