# Pixels or fields? Ground resolution vs. domain shift in UAV crop–weed segmentation

Code for the paper *"Pixels or fields? Measuring the effect of ground resolution on crop and weed segmentation across UAV datasets"* (M. A. R. Farhab, Miami University).

## Contents

| File | What it does |
|---|---|
| `gsd_vs_domain_weed_segmentation_farhabm.ipynb` | Full pipeline: data preparation, training of the four networks (U-Net, DeepLabV3+, SegFormer-B2, DINOv2-S) with three seeds, GSD simulation, cross-dataset evaluation, gap decomposition, bootstrap statistics and all figures. Saved with the outputs of the run reported in the paper. |
| `build_results.py` | Reads the executed notebook and writes the LaTeX tables and numbers used in the paper. |

## Data

The three public datasets are not included; download them from their providers:

- **PhenoBench**: https://www.phenobench.org
- **WeedsGalore**: https://github.com/GFZ/weedsgalore
- **WeedMap** (RedEdge-M tiles): https://projects.asl.ethz.ch/datasets/doku.php?id=weedmap:remotesensing2018weedmap

## How to run

1. Install Python 3.10+ with PyTorch and a CUDA GPU (the paper used one NVIDIA RTX 6000 Ada).
2. Open the notebook and set the dataset paths and `RUN_MODE` in Cell 1 (`'smoke'` for a quick test, `'full'` for the paper's experiments).
3. Run all cells. Finished runs are cached, so an interrupted run resumes where it stopped.
4. To regenerate the paper's tables: `python build_results.py gsd_vs_domain_weed_segmentation_farhabm.ipynb`

## Citation

If you use this code, please cite the paper (citation will be added on publication).
