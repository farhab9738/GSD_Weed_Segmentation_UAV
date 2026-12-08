#!/usr/bin/env python3
"""Turn a finished study notebook into the paper's tables and numbers.

Usage:  python build_results.py path/to/finished_notebook.ipynb
Writes: tables/*.tex and results_macros.tex (both \\input by main.tex).
Re-run it whenever the experiments are re-run, then re-upload those files to Overleaf.
"""
import json, re, sys, html, os

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_ORDER = ['U-Net', 'DeepLabV3+', 'SegFormer', 'DINOv2-S']
MKEY = {'U-Net': 'Unet', 'DeepLabV3+': 'Dlab', 'SegFormer': 'Segf', 'DINOv2-S': 'Dino'}
FULLNAME = {'U-Net': 'U-Net (ResNet-34)', 'DeepLabV3+': 'DeepLabV3+ (ResNet-34)',
            'SegFormer': 'SegFormer-B2', 'DINOv2-S': 'DINOv2-S/14'}

def short(name):
    for m in MODEL_ORDER:
        if name.startswith(m) or name.startswith(FULLNAME[m].split(' ')[0]):
            return m
    return name

# ---------------------------------------------------------------- parse the notebook
def read_tables(nb):
    tables, texts = [], []
    for c in nb['cells']:
        if c['cell_type'] != 'code':
            continue
        for o in c.get('outputs', []):
            h = o.get('data', {}).get('text/html')
            if h:
                h = ''.join(h)
                rows = []
                for r in re.findall(r'<tr>(.*?)</tr>', h, re.S):
                    cells = [html.unescape(re.sub('<.*?>', '', x)).strip()
                             for x in re.findall(r'<t[hd][^>]*>(.*?)</t[hd]>', r, re.S)]
                    if cells:
                        rows.append(cells)
                if rows:
                    tables.append(rows)
            t = ''.join(o.get('text', ''))
            if t:
                texts.append(t)
    return tables, '\n'.join(texts)

def find(tables, must):
    for t in tables:
        head = ' | '.join(t[0])
        if all(m in head for m in must):
            return t
    raise SystemExit(f'Table with columns {must} not found in the notebook outputs.')

def as_dicts(t):
    return [dict(zip(t[0], r)) for r in t[1:]]

def ms(s):
    """'0.8995 ± 0.0009' -> (0.8995, 0.0009); '0.8995' -> (0.8995, None); '–' -> (None, None)"""
    s = s.strip()
    if s in ('–', '-', ''):
        return None, None
    m = re.match(r'([+-]?\d*\.?\d+)\s*(?:±\s*([\d.]+))?', s)
    return float(m.group(1)), (float(m.group(2)) if m.group(2) else None)

def delta_ci(s):
    """'+0.2382 [+0.1289, +0.3978]' -> (0.2382, 0.1289, 0.3978)"""
    m = re.match(r'\s*([+-]?[\d.]+)\s*\[\s*([+-]?[\d.]+)\s*,\s*([+-]?[\d.]+)\s*\]', s)
    return (float(m.group(1)), float(m.group(2)), float(m.group(3))) if m else (None, None, None)

def share(s):
    m = re.match(r'\s*(-?\d+)%\s*\[\s*(-?\d+)\s*,\s*(-?\d+)\s*\]', s)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else (None, None, None)

# ---------------------------------------------------------------- LaTeX helpers
def f3(x):
    return '--' if x is None else f'{x:.3f}'

def pm(s, bold=False):
    m, sd = ms(s)
    if m is None:
        return '--'
    core = f'{m:.3f}'
    if bold:
        core = r'\textbf{' + core + '}'
    return core + (r'\,{\scriptsize$\pm$' + f'{sd:.3f}' + '}' if sd is not None else '')

def dci(s, signif_bold=True):
    d, lo, hi = delta_ci(s)
    if d is None:
        return '--'
    sig = lo is not None and (lo > 0 or hi < 0)
    core = f'{d:+.3f}'
    if signif_bold and sig:
        core = r'\textbf{' + core + '}'
    return core + r' {\scriptsize[' + f'{lo:+.3f}, {hi:+.3f}' + ']}'

def best_idx(vals, high=True):
    v = [x for x in vals if x is not None]
    if not v:
        return set()
    b = max(v) if high else min(v)
    return {i for i, x in enumerate(vals) if x is not None and abs(x - b) < 5e-5}

def write(name, text):
    os.makedirs(os.path.join(HERE, 'tables'), exist_ok=True)
    with open(os.path.join(HERE, 'tables', name), 'w') as f:
        f.write(text)

# ---------------------------------------------------------------- main
def main(path):
    nb = json.load(open(path))
    src = '\n'.join(''.join(c['source']) for c in nb['cells'] if c['cell_type'] == 'code')
    m = re.search(r"GSD_MM\s*=\s*\{'pb':\s*([\d.]+),\s*'wm':\s*([\d.]+)\}", src)
    gsd_wm = float(m.group(2)) if m else float('nan')
    m = re.search(r'LADDER_MM\s*=\s*\[([^\]]+)\]', src)
    ladder = [float(x) for x in m.group(1).split(',')] if m else []
    m = re.search(r'DEGRADE_RANGE_MM\s*=\s*\(([\d.]+),\s*([\d.]+)\)', src)
    deg_max = float(m.group(2)) if m else float('nan')
    m = re.search(r'LR_FACTORS\s*=\s*\[([^\]]+)\]', src)
    lr_factors = m.group(1) if m else ''
    tables, text = read_tables(nb)
    mode = 'full' if 'Results summary (full mode)' in text else 'smoke'
    seeds = re.search(r"seeds: \[([^\]]*)\]", text)
    n_seeds = len(seeds.group(1).split(',')) if seeds else 0

    T1 = as_dicts(find(tables, ['PhenoBench → PhenoBench mIoU', 'WeedMap → WeedMap mIoU']))
    T2 = as_dicts(find(tables, ['PhenoBench → WeedMap mIoU', 'WeedMap → PhenoBench mIoU']))
    PW = as_dicts(find(tables, ['Comparison', 'Verdict', 'Setting']))
    PUB = as_dicts(find(tables, ['Method', 'Split']))
    T3 = as_dicts(find(tables, ['Resolution loss', 'Domain loss']))
    T4 = as_dicts(find(tables, ['Gain of pb_degrade']))
    T5 = as_dicts(find(tables, ['RGB+NIR+RE', 'Gain [95% CI]']))
    T6 = as_dicts(find(tables, ['Params (M)']))
    try:
        SW = as_dicts(find(tables, ['holdout_mIoU', 'chosen']))
    except SystemExit:
        SW = []

    M = {}   # macros
    def mac(name, val):
        M[name] = val

    gs = f'{gsd_wm:g}'
    mac('GsdWM', gs)
    mac('NSeeds', str(n_seeds))
    mac('LadderList', ', '.join(f'{g:g}' for g in ladder))
    mac('DegradeMax', f'{deg_max:g}')
    fr = {'1 / 3': r'$\tfrac{1}{3}$', '1.0': '1', '3.0': '3', '9.0': '9'}
    mac('LrFactors', ', '.join(fr.get(x.strip(), x.strip()) for x in lr_factors.split(',')))

    # ---- Table 1: in-domain
    k = lambda pre, met: f'{pre} {met}'
    cols1 = [('PhenoBench → PhenoBench', 'mIoU'), ('PhenoBench → PhenoBench', 'IoU crop'), ('PhenoBench → PhenoBench', 'IoU weed'),
             ('WeedMap → WeedMap', 'mIoU'), ('WeedMap → WeedMap', 'IoU crop'), ('WeedMap → WeedMap', 'IoU weed')]
    rows = sorted(T1, key=lambda r: MODEL_ORDER.index(short(r['Model'])))
    best = [best_idx([ms(r[k(*c)])[0] for r in rows]) for c in cols1]
    lines = []
    for i, r in enumerate(rows):
        mm = short(r['Model'])
        cells = [pm(r[k(*c)], i in best[j]) for j, c in enumerate(cols1)]
        lines.append(f"{FULLNAME[mm]} & " + ' & '.join(cells) + r' \\')
        mac(f'PbIn{MKEY[mm]}Miou', f3(ms(r[k(*cols1[0])])[0]))
        mac(f'PbIn{MKEY[mm]}Weed', f3(ms(r[k(*cols1[2])])[0]))
        mac(f'WmIn{MKEY[mm]}Miou', f3(ms(r[k(*cols1[3])])[0]))
        mac(f'WmIn{MKEY[mm]}Weed', f3(ms(r[k(*cols1[5])])[0]))
    pub = [r for r in PUB if 'ours' not in r['Method']]
    publines = [f"{r['Method'].split(' (')[0]}$^\\dagger$ & {f3(ms(r['mIoU'])[0])} & {f3(ms(r['IoU crop'])[0])} & {f3(ms(r['IoU weed'])[0])} & & & \\\\" for r in pub]
    write('tab_indomain.tex', r"""\begin{table}[t]
\centering
\caption{In-domain accuracy (mean\,$\pm$\,s.d. over """ + str(n_seeds) + r""" seeds). PhenoBench: validation split at 1\,mm\,px$^{-1}$; WeedMap: test field 003 at its native GSD. Best mean per column in bold. $^\dagger$Published baselines on the PhenoBench \emph{hidden test} split, which includes an unseen field \citep{weyler2024phenobench}; they are not directly comparable with validation scores.}
\label{tab:indomain}
\small
\setlength{\tabcolsep}{4pt}
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{lcccccc}
\toprule
& \multicolumn{3}{c}{PhenoBench $\rightarrow$ PhenoBench} & \multicolumn{3}{c}{WeedMap $\rightarrow$ WeedMap} \\
\cmidrule(lr){2-4}\cmidrule(lr){5-7}
Model & mIoU & IoU crop & IoU weed & mIoU & IoU crop & IoU weed \\
\midrule
""" + '\n'.join(lines) + r"""
\midrule
""" + '\n'.join(publines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")
    pb_best = max(rows, key=lambda r: ms(r[k(*cols1[0])])[0])
    wm_best = max(rows, key=lambda r: ms(r[k(*cols1[3])])[0])
    mac('PbInBestModel', FULLNAME[short(pb_best['Model'])])
    mac('PbInBestMiou', f3(ms(pb_best[k(*cols1[0])])[0]))
    mac('PbInBestWeed', f3(ms(pb_best[k(*cols1[2])])[0]))
    mac('WmInBestModel', FULLNAME[short(wm_best['Model'])])
    mac('WmInBestMiou', f3(ms(wm_best[k(*cols1[3])])[0]))
    mac('WmInBestWeed', f3(ms(wm_best[k(*cols1[5])])[0]))
    pbw = [ms(r[k(*cols1[2])])[0] for r in rows]
    mac('PbInWeedMin', f3(min(pbw))); mac('PbInWeedMax', f3(max(pbw)))
    pbm = [ms(r[k(*cols1[0])])[0] for r in rows]
    mac('PbInMiouMin', f3(min(pbm))); mac('PbInMiouMax', f3(max(pbm)))
    wmm = [ms(r[k(*cols1[3])])[0] for r in rows]
    mac('WmInMiouMin', f3(min(wmm))); mac('WmInMiouMax', f3(max(wmm)))

    # ---- Table 2: cross-dataset (+ derived soil IoU = 3 mIoU - crop - weed, exact for seed means)
    rows = sorted(T2, key=lambda r: MODEL_ORDER.index(short(r['Model'])))
    lines, soils = [], {'pw': [], 'wp': []}
    for r in rows:
        mm = short(r['Model'])
        cells = []
        for pre, tag in [('PhenoBench → WeedMap', 'pw'), ('WeedMap → PhenoBench', 'wp')]:
            mi, cr, we = (ms(r[f'{pre} {x}'])[0] for x in ['mIoU', 'IoU crop', 'IoU weed'])
            soil = 3 * mi - cr - we
            soils[tag].append(soil)
            cells += [pm(r[f'{pre} mIoU']), f3(soil), pm(r[f'{pre} IoU crop']), pm(r[f'{pre} IoU weed'])]
            mac(f"{'PbWm' if tag == 'pw' else 'WmPb'}{MKEY[mm]}Miou", f3(mi))
            mac(f"{'PbWm' if tag == 'pw' else 'WmPb'}{MKEY[mm]}Weed", f3(we))
        lines.append(f"{FULLNAME[mm]} & " + ' & '.join(cells) + r' \\')
    for tag, nm in [('pw', 'PbWm'), ('wp', 'WmPb')]:
        mac(f'{nm}SoilMin', f3(min(soils[tag]))); mac(f'{nm}SoilMax', f3(max(soils[tag])))
    pwm = [ms(r['PhenoBench → WeedMap mIoU'])[0] for r in rows]
    wpm = [ms(r['WeedMap → PhenoBench mIoU'])[0] for r in rows]
    pww = [ms(r['PhenoBench → WeedMap IoU weed'])[0] for r in rows]
    wpw = [ms(r['WeedMap → PhenoBench IoU weed'])[0] for r in rows]
    mac('PbWmMiouMin', f3(min(pwm))); mac('PbWmMiouMax', f3(max(pwm)))
    mac('WmPbMiouMin', f3(min(wpm))); mac('WmPbMiouMax', f3(max(wpm)))
    mac('PbWmWeedMax', f3(max(pww))); mac('WmPbWeedMax', f3(max(wpw)))
    write('tab_cross.tex', r"""\begin{table}[t]
\centering
\caption{Cross-dataset accuracy with matched ground resolution, scored on the """ + gs + r"""\,mm ground grid (mean\,$\pm$\,s.d. over """ + str(n_seeds) + r""" seeds). Soil IoU is derived from the seed means as $3\,\mathrm{mIoU}-\mathrm{IoU}_\mathrm{crop}-\mathrm{IoU}_\mathrm{weed}$.}
\label{tab:cross}
\small
\setlength{\tabcolsep}{3pt}
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{lcccccccc}
\toprule
& \multicolumn{4}{c}{PhenoBench $\rightarrow$ WeedMap} & \multicolumn{4}{c}{WeedMap $\rightarrow$ PhenoBench} \\
\cmidrule(lr){2-5}\cmidrule(lr){6-9}
Model & mIoU & soil & crop & weed & mIoU & soil & crop & weed \\
\midrule
""" + '\n'.join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")

    # ---- Table 3: decomposition
    def recipe_of(s):
        if 'augment' in s:
            return 'aug'
        if 'resampled' in s:
            return 'low'
        return 'nat'
    col_in = next(c for c in T3[0] if c.startswith('In-domain'))
    col_gsd = next(c for c in T3[0] if c.startswith('GSD-only'))
    blocks = {'nat': [], 'aug': [], 'low': []}
    shares = {'nat': {'mIoU': [], 'IoU weed': []}, 'aug': {'mIoU': [], 'IoU weed': []}}
    resl = {'nat': {'mIoU': [], 'IoU weed': []}, 'aug': {'mIoU': [], 'IoU weed': []}}
    doml = {'nat': {'mIoU': [], 'IoU weed': []}, 'aug': {'mIoU': [], 'IoU weed': []}, 'low': {'mIoU': [], 'IoU weed': []}}
    gsdv, crossv, gridv, dom_ns = {}, {}, {}, {}
    for r in sorted(T3, key=lambda r: (MODEL_ORDER.index(short(r['Model'])), r['Metric'] != 'mIoU')):
        rc = recipe_of(r['Recipe'])
        mm, met = short(r['Model']), r['Metric']
        rl = delta_ci(r['Resolution loss [95% CI]'])
        dl = delta_ci(r['Domain loss [95% CI]'])
        sh = share(r['Resolution share of gap'])
        doml[rc][met].append(dl[0])
        if rc in shares and sh[0] is not None:
            shares[rc][met].append(sh[0]); resl[rc][met].append(rl[0])
        shs = '--' if sh[0] is None else f'{sh[0]}\\% {{\\scriptsize[{sh[1]}, {sh[2]}]}}'
        metname = 'mIoU' if met == 'mIoU' else 'weed'
        if rc == 'low':
            blocks[rc].append(f"{FULLNAME[mm]} & {metname} & -- & {pm(r[col_gsd])} & {pm(r['Real cross (WeedMap)'])} & -- & {dci(r['Domain loss [95% CI]'], False)} & -- \\\\")
        else:
            blocks[rc].append(f"{FULLNAME[mm]} & {metname} & {pm(r[col_in])} & {pm(r[col_gsd])} & {pm(r['Real cross (WeedMap)'])} & "
                              f"{dci(r['Resolution loss [95% CI]'], False)} & {dci(r['Domain loss [95% CI]'], False)} & {shs} \\\\")
            mac(f"Res{rc.capitalize()}{MKEY[mm]}{'Miou' if met == 'mIoU' else 'Weed'}", f3(rl[0]))
            mac(f"Share{rc.capitalize()}{MKEY[mm]}{'Miou' if met == 'mIoU' else 'Weed'}", str(sh[0]))
        mac(f"Dom{rc.capitalize()}{MKEY[mm]}{'Miou' if met == 'mIoU' else 'Weed'}", f3(dl[0]))
        tg = 'Miou' if met == 'mIoU' else 'Weed'
        mac(f"Gsd{rc.capitalize()}{MKEY[mm]}{tg}", f3(ms(r[col_gsd])[0]))
        mac(f"Cross{rc.capitalize()}{MKEY[mm]}{tg}", f3(ms(r['Real cross (WeedMap)'])[0]))
        if rc != 'low':
            mac(f"Grid{rc.capitalize()}{MKEY[mm]}{tg}", f3(ms(r[col_in])[0]))
        gsdv.setdefault((rc, tg), []).append(ms(r[col_gsd])[0])
        crossv.setdefault((rc, tg), []).append(ms(r['Real cross (WeedMap)'])[0])
        if rc != 'low':
            gridv.setdefault((rc, tg), []).append(ms(r[col_in])[0])
        if dl[1] <= 0 <= dl[2]:
            dom_ns.setdefault((rc, tg), []).append(mm)
    for rc in ['nat', 'aug']:
        for met, tag in [('mIoU', 'Miou'), ('IoU weed', 'Weed')]:
            if shares[rc][met]:
                mac(f'Share{rc.capitalize()}{tag}Min', str(min(shares[rc][met])))
                mac(f'Share{rc.capitalize()}{tag}Max', str(max(shares[rc][met])))
                mac(f'Res{rc.capitalize()}{tag}Min', f3(min(resl[rc][met])))
                mac(f'Res{rc.capitalize()}{tag}Max', f3(max(resl[rc][met])))
    for d, nm in [(gsdv, 'Gsd'), (crossv, 'Cross'), (gridv, 'Grid')]:
        for (rc, tg), v in d.items():
            mac(f'{nm}{rc.capitalize()}{tg}Min', f3(min(v))); mac(f'{nm}{rc.capitalize()}{tg}Max', f3(max(v)))
    for rc in ['nat', 'aug', 'low']:
        for tg in ['Miou', 'Weed']:
            mac(f'DomNs{rc.capitalize()}{tg}', str(len(dom_ns.get((rc, tg), []))))
    for rc in doml:
        for met, tag in [('mIoU', 'Miou'), ('IoU weed', 'Weed')]:
            if doml[rc][met]:
                mac(f'Dom{rc.capitalize()}{tag}Min', f3(min(doml[rc][met])))
                mac(f'Dom{rc.capitalize()}{tag}Max', f3(max(doml[rc][met])))
    write('tab_decomposition.tex', r"""\begin{table*}[t]
\centering
\caption{Decomposition of the PhenoBench\,$\rightarrow$\,WeedMap gap, all scores on the """ + gs + r"""\,mm ground grid (mean\,$\pm$\,s.d. over seeds; differences with 95\,\% hierarchical-bootstrap CIs). \emph{In-domain}: PhenoBench val at 1\,mm, predictions pooled to the grid. \emph{GSD-only}: the same images degraded to """ + gs + r"""\,mm. \emph{Real cross}: WeedMap test field. Resolution loss = in-domain $-$ GSD-only; domain loss = GSD-only $-$ real cross; share = resolution loss / total gap.}
\label{tab:decomp}
\small
\setlength{\tabcolsep}{3pt}
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{llcccccc}
\toprule
Model & Metric & In-domain & GSD-only & Real cross & Resolution loss & Domain loss & Res.\ share \\
\midrule
\multicolumn{8}{l}{\emph{(a) Trained on PhenoBench at 1\,mm}} \\
""" + '\n'.join(blocks['nat']) + r"""
\midrule
\multicolumn{8}{l}{\emph{(b) Trained on PhenoBench at 1\,mm with GSD augmentation}} \\
""" + '\n'.join(blocks['aug']) + r"""
\midrule
\multicolumn{8}{l}{\emph{(c) Trained on PhenoBench resampled to """ + gs + r"""\,mm}} \\
""" + '\n'.join(blocks['low']) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table*}
""")

    # ---- Table 4: remedies
    cols = list(T4[0].keys())
    c_nat = next(c for c in cols if c.startswith('PhenoBench @ 1 mm: '))
    c_aug = next(c for c in cols if 'augment' in c and 'PB→WM' in c)
    c_low = next(c for c in cols if 'resampled' in c)
    c_ga = next(c for c in cols if c.startswith('Gain of pb_degrade'))
    c_gl = next(c for c in cols if c.startswith('Gain of pb_lowres'))
    c_cost = next(c for c in cols if c.startswith('In-domain cost'))
    lines, gains_aug, costs = [], {'mIoU': [], 'IoU weed': []}, {'mIoU': [], 'IoU weed': []}
    sig_aug = {'mIoU': 0, 'IoU weed': 0}
    sig_low_neg = {'mIoU': 0, 'IoU weed': 0}
    sig_low_pos = {'mIoU': 0, 'IoU weed': 0}
    for r in sorted(T4, key=lambda r: (MODEL_ORDER.index(short(r['Model'])), r['Metric'] != 'mIoU')):
        mm, met = short(r['Model']), r['Metric']
        ga, gl, co = delta_ci(r[c_ga]), delta_ci(r[c_gl]), delta_ci(r[c_cost])
        gains_aug[met].append(ga[0]); costs[met].append(co[0])
        if ga[1] > 0:
            sig_aug[met] += 1
        if gl[2] < 0:
            sig_low_neg[met] += 1
        if gl[1] > 0:
            sig_low_pos[met] += 1
        tag = 'Miou' if met == 'mIoU' else 'Weed'
        mac(f'GainAug{MKEY[mm]}{tag}', f'{ga[0]:+.3f}'); mac(f'GainLow{MKEY[mm]}{tag}', f'{gl[0]:+.3f}')
        mac(f'CostAug{MKEY[mm]}{tag}', f'{co[0]:+.3f}')
        lines.append(f"{FULLNAME[mm]} & {'mIoU' if met == 'mIoU' else 'weed'} & {pm(r[c_nat])} & {pm(r[c_aug])} & {pm(r[c_low])} & {dci(r[c_ga])} & {dci(r[c_gl])} & {dci(r[c_cost])} \\\\")
    for met, tag in [('mIoU', 'Miou'), ('IoU weed', 'Weed')]:
        mac(f'GainAug{tag}Min', f'{min(gains_aug[met]):+.3f}'); mac(f'GainAug{tag}Max', f'{max(gains_aug[met]):+.3f}')
        mac(f'CostAug{tag}Min', f'{min(costs[met]):+.3f}'); mac(f'CostAug{tag}Max', f'{max(costs[met]):+.3f}')
        mac(f'CostAug{tag}Abs', f'{(abs(min(costs[met])) + 0.0005):.3f}' if min(costs[met]) < 0 else '0.000')
        mac(f'SigAug{tag}', str(sig_aug[met]))
        mac(f'SigLowNeg{tag}', str(sig_low_neg[met])); mac(f'SigLowPos{tag}', str(sig_low_pos[met]))
    write('tab_remedies.tex', r"""\begin{table*}[t]
\centering
\caption{PhenoBench\,$\rightarrow$\,WeedMap accuracy for three training recipes, gains over native 1\,mm training, and the in-domain cost of GSD augmentation (PhenoBench val at 1\,mm). Differences with 95\,\% CIs; bold = CI excludes zero.}
\label{tab:remedies}
\small
\setlength{\tabcolsep}{3pt}
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{llcccccc}
\toprule
& & \multicolumn{3}{c}{PhenoBench $\rightarrow$ WeedMap} & \multicolumn{2}{c}{Gain vs.\ native} & In-domain cost \\
\cmidrule(lr){3-5}\cmidrule(lr){6-7}\cmidrule(lr){8-8}
Model & Metric & Native 1\,mm & + GSD aug. & At """ + gs + r"""\,mm & + GSD aug. & At """ + gs + r"""\,mm & of GSD aug. \\
\midrule
""" + '\n'.join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table*}
""")

    # ---- Table 5: spectral bands
    lines, n_sig_pos, n_sig_neg = [], 0, 0
    for r in sorted(T5, key=lambda r: (MODEL_ORDER.index(short(r['Model'])), ['mIoU', 'IoU crop', 'IoU weed'].index(r['Metric']))):
        mm = short(r['Model'])
        g = delta_ci(r['Gain [95% CI]'])
        if g[1] > 0: n_sig_pos += 1
        if g[2] < 0: n_sig_neg += 1
        lines.append(f"{FULLNAME[mm]} & {r['Metric'].replace('IoU ', '')} & {pm(r['RGB'])} & {pm(r['RGB+NIR+RE'])} & {dci(r['Gain [95% CI]'])} \\\\")
    mac('MsSigPos', str(n_sig_pos)); mac('MsSigNeg', str(n_sig_neg)); mac('MsTotal', str(len(T5)))
    write('tab_spectral.tex', r"""\begin{table}[t]
\centering
\caption{WeedMap test field with RGB or RGB+NIR+red-edge input (identical networks; first layer widened). Gains with 95\,\% CIs; bold = CI excludes zero.}
\label{tab:spectral}
\small
\setlength{\tabcolsep}{3pt}
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{llccc}
\toprule
Model & Metric & RGB & RGB+NIR+RE & Gain \\
\midrule
""" + '\n'.join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")

    # ---- Table 6: cost
    lines = []
    for r in sorted(T6, key=lambda r: MODEL_ORDER.index(short(r['Model']))):
        mm = short(r['Model'])
        lines.append(f"{FULLNAME[mm]} & {r['Params (M)']} & {r['GMACs @512²']} & {r['ms / PhenoBench image (1024²)']} & {r['ms / WeedMap tile (480×360)']} & {r['Train min (PB, per seed)']} \\\\")
    gpu = re.search(r'Table 6\. Cost on (.*?) \(', text)
    mac('Gpu', gpu.group(1) if gpu else 'GPU')
    write('tab_cost.tex', r"""\begin{table}[t]
\centering
\caption{Model size and cost on one \Gpu{} (fp16 inference, batch 1). GMACs at $512\times512$ input; training time is one PhenoBench run (12\,000 iterations).}
\label{tab:cost}
\small
\setlength{\tabcolsep}{4pt}
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{lccccc}
\toprule
Model & Params (M) & GMACs & ms/PB image & ms/WM tile & Train (min) \\
\midrule
""" + '\n'.join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")

    # ---- Appendix: pairwise differences and LR sweep
    lines = []
    for r in PW:
        a, b = r['Comparison'].split(' − ')
        lines.append(f"{r['Setting'].replace('→', '$\\rightarrow$')} & {r['Metric'].replace('IoU ', '')} & {a} $-$ {b} & {dci(r['Δ'] + ' ' + r['95% CI'])} \\\\")
    write('tab_pairwise.tex', r"""\begingroup\small
\setlength{\tabcolsep}{4pt}
\begin{longtable}{lllc}
\caption{All pairwise model differences (hierarchical bootstrap over seeds and test images; bold = 95\,\% CI excludes zero).}\label{tab:pairwise}\\
\toprule
Setting & Metric & Comparison & Difference [95\,\% CI] \\
\midrule
\endfirsthead
\toprule
Setting & Metric & Comparison & Difference [95\,\% CI] \\
\midrule
\endhead
""" + '\n'.join(lines) + r"""
\bottomrule
\end{longtable}
\endgroup
""")
    if SW:
        lines = []
        for r in SW:
            chosen = r['chosen'] == 'True'
            lines.append(f"{'PhenoBench' if r['Source'] == 'pb' else 'WeedMap'} & {FULLNAME[short(r['Model'])]} & {r['lr']} & {r['holdout_mIoU']}{' $\\star$' if chosen else ''} \\\\")
        write('tab_lrsweep.tex', r"""\begin{table}[!htbp]
\centering
\caption{Learning-rate selection on the source holdout ($\star$ = chosen). Short runs (3000 iterations PhenoBench, 2000 WeedMap), seed 0.}
\label{tab:lrsweep}
\small
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{llcc}
\toprule
Source & Model & Learning rate & Holdout mIoU \\
\midrule
""" + '\n'.join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")
    else:
        write('tab_lrsweep.tex', '% LR sweep table not found in the notebook\n')

    # ================= v3 additions (optional: only if the notebook contains them) =================
    def opt(must):
        try:
            return as_dicts(find(tables, must))
        except SystemExit:
            return None
    T7 = opt(['IoU vegetation', 'weed→crop', 'crop–weed swap'])
    T9 = opt(['Recipe', 'IoU vegetation', 'IoU crop'])
    T10 = opt(['Pair', 'Recipe', 'Resolution share'])
    T11 = opt(['Pair', 'Domain loss, native', 'Verdict'])
    TS3 = opt(['Chosen lr', 'Verdict'])
    mac('HasThird', 'true' if T10 else 'false')

    if T7:
        settings_order = ['PB→PB (1 mm)', 'PB→PB at 10 mm (GSD-only)', 'PB→WM', 'PB+aug→PB at 10 mm', 'PB+aug→WM', 'WM→WM', 'WM→PB at 10 mm']
        nice = {'PB→PB (1 mm)': 'PB $\\rightarrow$ PB (1\\,mm)', 'PB→PB at 10 mm (GSD-only)': 'PB $\\rightarrow$ PB at ' + gs + '\\,mm',
                'PB→WM': 'PB $\\rightarrow$ WM', 'PB+aug→PB at 10 mm': 'PB+aug $\\rightarrow$ PB at ' + gs + '\\,mm',
                'PB+aug→WM': 'PB+aug $\\rightarrow$ WM', 'WM→WM': 'WM $\\rightarrow$ WM', 'WM→PB at 10 mm': 'WM $\\rightarrow$ PB at ' + gs + '\\,mm'}
        cols = ['IoU vegetation', 'IoU weed', 'weed→weed', 'weed→crop', 'weed→soil', 'crop→crop', 'crop→weed', 'crop–weed swap']
        tag = {'IoU vegetation': 'Veg', 'IoU weed': 'Weed', 'weed→weed': 'WtoW', 'weed→crop': 'WtoC', 'weed→soil': 'WtoS',
               'crop→crop': 'CtoC', 'crop→weed': 'CtoW', 'crop–weed swap': 'Swap'}
        stag = {'PB→PB (1 mm)': 'PbPb', 'PB→PB at 10 mm (GSD-only)': 'PbGsd', 'PB→WM': 'PbWm', 'PB+aug→PB at 10 mm': 'AugGsd',
                'PB+aug→WM': 'AugWm', 'WM→WM': 'WmWm', 'WM→PB at 10 mm': 'WmPb'}
        lines = []
        for st in settings_order:
            rows_ = [r for r in T7 if r['Setting'] == st]
            if not rows_:
                continue
            cells = []
            for c in cols:
                v = [ms(r[c])[0] for r in rows_]
                mean = sum(v) / len(v)
                cells.append(f'{mean:.2f} {{\\scriptsize[{min(v):.2f}--{max(v):.2f}]}}')
                mac(f'Cf{stag[st]}{tag[c]}', f'{mean:.2f}')
                mac(f'Cf{stag[st]}{tag[c]}Min', f'{min(v):.2f}'); mac(f'Cf{stag[st]}{tag[c]}Max', f'{max(v):.2f}')
                mac(f'Cf{stag[st]}{tag[c]}Pct', f'{100 * mean:.0f}')
            lines.append(nice[st] + ' & ' + ' & '.join(cells) + r' \\')
        write('tab_confusion.tex', r"""\begin{table*}[t]
\centering
\caption{Where crop and weed pixels go, scored on the """ + gs + r"""\,mm grid: mean over the four networks (seed means), with the range across networks in brackets. Vegetation IoU merges crop and weed against soil; ``weed$\rightarrow$crop'' is the share of true weed pixels predicted as crop; the swap share is the fraction of correctly detected vegetation pixels that received the wrong vegetation class. Per-network values with seed s.d.\ are in Table~\ref{tab:confusion-full}.}
\label{tab:confusion}
\small
\setlength{\tabcolsep}{3pt}
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{lcccccccc}
\toprule
& \multicolumn{2}{c}{IoU} & \multicolumn{3}{c}{True weed predicted as} & \multicolumn{2}{c}{True crop predicted as} & \\
\cmidrule(lr){2-3}\cmidrule(lr){4-6}\cmidrule(lr){7-8}
Setting & vegetation & weed & weed & crop & soil & crop & weed & Swap share \\
\midrule
""" + '\n'.join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table*}
""")
        def pm2(v):
            m = re.match(r'\s*([-+]?[0-9.]+)\s*±\s*([0-9.]+)', str(v))
            if not m:
                return str(v)
            return f"{float(m.group(1)):.2f}\\,{{\\scriptsize$\\pm${float(m.group(2)):.2f}}}"
        SHORTNAME = {'U-Net': 'U-Net', 'DeepLabV3+': 'DeepLabV3+', 'SegFormer': 'SegFormer-B2', 'DINOv2-S': 'DINOv2-S'}
        lines = []
        for st in settings_order:
            rows = sorted([r for r in T7 if r['Setting'] == st], key=lambda r: MODEL_ORDER.index(short(r['Model'])))
            if not rows:
                continue
            lines.append(r'\multicolumn{9}{l}{\emph{' + nice[st] + r'}} \\')
            for r in rows:
                lines.append(r'\quad ' + SHORTNAME.get(short(r['Model']), FULLNAME[short(r['Model'])]) + ' & ' + ' & '.join(pm2(r[c]) for c in cols) + r' \\')
        write('tab_confusion_full.tex', r"""\begingroup\footnotesize
\setlength{\tabcolsep}{3pt}
\begin{longtable}{lcccccccc}
\caption{Crop--weed confusion per network (mean\,$\pm$\,s.d.\ over seeds); columns as in Table~\ref{tab:confusion}. W: weed; C: crop; S: soil.}\label{tab:confusion-full}\\
\toprule
Model & Veg.\ IoU & Weed IoU & W$\rightarrow$W & W$\rightarrow$C & W$\rightarrow$S & C$\rightarrow$C & C$\rightarrow$W & Swap \\
\midrule
\endfirsthead
\toprule
Model & Veg.\ IoU & Weed IoU & W$\rightarrow$W & W$\rightarrow$C & W$\rightarrow$S & C$\rightarrow$C & C$\rightarrow$W & Swap \\
\midrule
\endhead
""" + '\n'.join(lines) + r"""
\bottomrule
\end{longtable}
\endgroup
""")

    if T9:
        lines, nat = [], []
        for r in sorted(T9, key=lambda r: (MODEL_ORDER.index(short(r['Model'])), 'augment' in r['Recipe'])):
            aug = 'augment' in r['Recipe']
            lines.append(f"{FULLNAME[short(r['Model'])]} & {'+ GSD aug.' if aug else 'native'} & {pm(r['mIoU'])} & {pm(r['IoU crop'])} & {pm(r['IoU weed'])} & {pm(r['IoU vegetation'])} \\\\")
            if not aug:
                nat.append(ms(r['mIoU'])[0])
        mac('WgInMiouMin', f3(min(nat))); mac('WgInMiouMax', f3(max(nat)))
        write('tab_wg_indomain.tex', r"""\begin{table}[!htbp]
\centering
\caption{WeedsGalore test split, in-domain at 2.5\,mm (mean\,$\pm$\,s.d.\ over seeds).}
\label{tab:wg-indomain}
\small
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{llcccc}
\toprule
Model & Recipe & mIoU & IoU crop & IoU weed & IoU vegetation \\
\midrule
""" + '\n'.join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")

    if T10:
        ptag = {'PhenoBench → WeedMap': 'PW', 'PhenoBench → WeedsGalore': 'PG', 'WeedsGalore → WeedMap': 'GW'}
        acc = {}
        blocks = {}
        for r in T10:
            pt, rc, mm, met = ptag[r['Pair']], ('Aug' if r['Recipe'] == 'GSD aug.' else 'Nat'), short(r['Model']), r['Metric']
            mt = {'IoU weed': 'Weed', 'IoU vegetation': 'Veg', 'mIoU': 'Miou'}[met]
            rl, dl, sh = delta_ci(r['Resolution loss [95% CI]']), delta_ci(r['Domain loss [95% CI]']), share(r['Resolution share'])
            for nm, v in [('In', ms(r['In-domain'])[0]), ('Gsd', ms(r['GSD-only'])[0]), ('X', ms(r['Real cross'])[0]),
                          ('Res', rl[0]), ('Dom', dl[0])] + ([('Share', sh[0])] if sh[0] is not None else []):
                acc.setdefault((pt, rc, mt, nm), []).append(v)
                mac(f'P{pt}{rc}{MKEY[mm]}{mt}{nm}', f3(v) if nm != 'Share' else str(v))
            if pt != 'PW' and met in ('IoU weed', 'mIoU'):
                shs = '--' if sh[0] is None else f'{sh[0]}\\% {{\\scriptsize[{sh[1]}, {sh[2]}]}}'
                blocks.setdefault((pt, rc), []).append(
                    f"{FULLNAME[mm]} & {'weed' if met == 'IoU weed' else 'mIoU'} & {pm(r['In-domain'])} & {pm(r['GSD-only'])} & {pm(r['Real cross'])} & "
                    f"{dci(r['Resolution loss [95% CI]'], False)} & {dci(r['Domain loss [95% CI]'], False)} & {shs} \\\\")
        for (pt, rc, mt, nm), v in acc.items():
            fmtv = (lambda x: str(x)) if nm == 'Share' else f3
            mac(f'P{pt}{rc}{mt}{nm}Min', fmtv(min(v))); mac(f'P{pt}{rc}{mt}{nm}Max', fmtv(max(v)))
        def order(rows_):
            return rows_
        body = ''
        for pt, title in [('PG', 'PhenoBench $\\rightarrow$ WeedsGalore (1 $\\rightarrow$ 2.5\\,mm; scored on the 2.5\\,mm grid)'),
                          ('GW', 'WeedsGalore $\\rightarrow$ WeedMap (2.5 $\\rightarrow$ ' + gs + '\\,mm; scored on the ' + gs + '\\,mm grid)')]:
            for rc, rt in [('Nat', 'trained natively'), ('Aug', 'trained with GSD augmentation')]:
                if (pt, rc) in blocks:
                    body += '\\midrule\n\\multicolumn{8}{l}{\\emph{' + title + ', ' + rt + '}} \\\\\n' + '\n'.join(blocks[(pt, rc)]) + '\n'
        write('tab_three_pairs.tex', r"""\begin{table*}[t]
\centering
\caption{Gap decomposition (Eq.~\ref{eq:decomp}) for the two dataset pairs that involve WeedsGalore (mean\,$\pm$\,s.d.\ over seeds; differences with 95\,\% CIs). The PhenoBench\,$\rightarrow$\,WeedMap pair is in Table~\ref{tab:decomp}. Crop IoU is omitted because the crop species differs between the datasets.}
\label{tab:threepairs}
\small
\setlength{\tabcolsep}{3pt}
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{llcccccc}
\toprule
Model & Metric & In-domain & GSD-only & Real cross & Resolution loss & Domain loss & Res.\ share \\
""" + body + r"""\bottomrule
\end{tabular}
\end{adjustbox}
\end{table*}
""")

    if T11:
        ptag = {'PhenoBench → WeedMap': 'PW', 'PhenoBench → WeedsGalore': 'PG', 'WeedsGalore → WeedMap': 'GW'}
        rows_ = {}
        counts = {}
        for r in T11:
            pt, mm, mt = ptag[r['Pair']], short(r['Model']), ('Weed' if r['Metric'] == 'IoU weed' else 'Veg')
            rows_.setdefault((r['Pair'], mm), {})[mt] = r
            v = r['Verdict']
            key = 'Conf' if v == 'masking confirmed' else ('Rev' if v == 'reversed' else 'Ns')
            counts[(pt, mt, key)] = counts.get((pt, mt, key), 0) + 1
        for pt in ['PW', 'PG', 'GW']:
            for mt in ['Weed', 'Veg']:
                for key in ['Conf', 'Rev', 'Ns']:
                    mac(f'Mask{pt}{mt}{key}', str(counts.get((pt, mt, key), 0)))
        lines = []
        for pair in ['PhenoBench → WeedMap', 'PhenoBench → WeedsGalore', 'WeedsGalore → WeedMap']:
            for mm in MODEL_ORDER:
                d = rows_.get((pair, mm))
                if not d:
                    continue
                cells = []
                for mt in ['Weed', 'Veg']:
                    r = d.get(mt)
                    if r is None:
                        cells += ['--', '--']; continue
                    cells += [dci(r['Increase [95% CI]']), {'masking confirmed': 'larger', 'reversed': 'smaller', 'n.s.': 'n.s.'}[r['Verdict']]]
                lines.append(f"{pair.replace('→', '$\\rightarrow$')} & {FULLNAME[mm]} & " + ' & '.join(cells) + r' \\')
        write('tab_masking.tex', r"""\begin{table*}[t]
\centering
\caption{Masking test: change in the measured domain loss when it is estimated with GSD-augmented (resolution-robust) instead of natively trained networks, with 95\,\% CIs. ``Larger'': significantly larger domain loss once the resolution failure is removed.}
\label{tab:masking}
\small
\setlength{\tabcolsep}{3pt}
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{llcccc}
\toprule
& & \multicolumn{2}{c}{Weed IoU} & \multicolumn{2}{c}{Vegetation IoU} \\
\cmidrule(lr){3-4}\cmidrule(lr){5-6}
Pair & Model & Change & Verdict & Change & Verdict \\
\midrule
""" + '\n'.join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table*}
""")

    if TS3:
        ok = sum(1 for r in TS3 if r['Verdict'] == 'optimum confirmed')
        mac('LrEdgeChecked', str(len(TS3))); mac('LrEdgeConfirmed', str(ok))
        lines = [f"{'PhenoBench' if r['Source'] == 'pb' else 'WeedMap'} & {FULLNAME[short(r['Model'])]} & {r['Chosen lr']} & {r['Holdout mIoU (chosen)']} & {r['Next lr (x3)']} & {r['Holdout mIoU (next)']} \\\\" for r in TS3]
        write('tab_lredge.tex', r"""\begin{table}[!htbp]
\centering
\caption{Learning rates selected at the upper edge of the sweep, re-checked one step ($\times3$) higher on the source holdout (seed 0, short runs).}
\label{tab:lredge}
\small
\begin{adjustbox}{max width=\linewidth}
\begin{tabular}{llcccc}
\toprule
Source & Model & Chosen lr & Holdout mIoU & Next lr & Holdout mIoU \\
\midrule
""" + '\n'.join(lines) + r"""
\bottomrule
\end{tabular}
\end{adjustbox}
\end{table}
""")

    # official PhenoBench evaluator vs our metric code (seed-0 models, val split)
    off = []
    for seg in text.split('=== Official evaluation, ')[1:]:
        name = seg.split(', seed 0')[0]
        mm_ = re.search(r'IoU \(crop\):\s*([\d.]+)\s*IoU \(weed\):\s*([\d.]+)\s*mIoU\s*:\s*([\d.]+)', seg)
        if mm_:
            off.append((name, *mm_.groups()))
    ours = opt(['Our mIoU (seed 0)'])
    matched = []
    if off and ours:
        od = {short(r['Model']): r for r in ours}
        for name, c, w, m in off:
            r = od.get(short(name))
            if r and abs(float(m) / 100 - float(r['Our mIoU (seed 0)'])) < 6e-4 and abs(float(w) / 100 - float(r['Our IoU weed'])) < 6e-4:
                matched.append(FULLNAME[short(name)])
    mac('OfficialMatched', str(len(matched)))
    mac('OfficialModels', ' and '.join(matched) if len(matched) <= 2 else ', '.join(matched[:-1]) + ' and ' + matched[-1])

    # ---- macros file
    provisional = (mode != 'full') or abs(gsd_wm - 10.0) > 0.5
    with open(os.path.join(HERE, 'results_macros.tex'), 'w') as f:
        f.write('% AUTO-GENERATED by build_results.py from ' + os.path.basename(path) + ' -- do not edit by hand\n')
        f.write(('\\provisionaltrue' if provisional else '\\provisionalfalse') + '\n')
        for name, val in sorted(M.items()):
            f.write(f'\\newcommand{{\\{name}}}{{{val}}}\n')
    print(f'mode={mode} seeds={n_seeds} WeedMap GSD={gsd_wm:g} mm -> provisional={provisional}; {len(M)} macros; tables written.')

if __name__ == '__main__':
    main(sys.argv[1])
