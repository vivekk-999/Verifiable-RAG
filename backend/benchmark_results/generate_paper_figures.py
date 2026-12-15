import os
import matplotlib.pyplot as plt
import numpy as np

# Set publication style
plt.rcParams['font.family'] = 'serif'
plt.rcParams['font.serif'] = ['Times New Roman', 'DejaVu Serif', 'Times', 'serif']
plt.rcParams['mathtext.fontset'] = 'stix'
plt.rcParams['axes.edgecolor'] = '#333333'
plt.rcParams['axes.linewidth'] = 0.8
plt.rcParams['xtick.color'] = '#333333'
plt.rcParams['ytick.color'] = '#333333'
plt.rcParams['xtick.major.size'] = 3
plt.rcParams['ytick.major.size'] = 3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FIG_DIR = os.path.join(BASE_DIR, "figures")
os.makedirs(FIG_DIR, exist_ok=True)

# Common palette
COLOR_A = '#5c768d'  # Dense
COLOR_B = '#3b82a6'  # BM25 + Dense RRF
COLOR_C = '#1f4e79'  # VERIFIABLE RAG

systems = ['Dense Baseline\n(System A)', 'BM25 + Dense RRF\n(System B)', 'VERIFIABLE RAG\n(System C)']

# -------------------------------------------------------------
# FIG 2: RETRIEVAL RECALL COMPARISON
# -------------------------------------------------------------
fig, ax = plt.subplots(figsize=(3.4, 2.3), dpi=300)
recall_vals = [74.0, 94.0, 96.0]
bars = ax.bar([0, 1, 2], recall_vals, width=0.55, color=[COLOR_A, COLOR_B, COLOR_C], edgecolor='black', linewidth=0.6)

for bar in bars:
    yval = bar.get_height()
    ax.text(bar.get_x() + bar.get_width()/2.0, yval + 1.5, f"{yval:.1f}%", ha='center', va='bottom', fontsize=8, fontweight='bold', color='#111111')

ax.set_ylabel('Retrieval Recall (%)', fontsize=8.5, labelpad=4)
ax.set_ylim(0, 110)
ax.set_xticks([0, 1, 2])
ax.set_xticklabels(systems, fontsize=7.5)
ax.tick_params(axis='y', labelsize=8)
ax.grid(axis='y', linestyle='--', alpha=0.5, linewidth=0.5)
ax.set_axisbelow(True)
fig2_path = os.path.join(FIG_DIR, "fig2_retrieval_recall.png")
fig.savefig(fig2_path, dpi=300, bbox_inches='tight')
plt.close(fig)
print(f"Generated {fig2_path}")

# -------------------------------------------------------------
# FIG 3: ANSWER CORRECTNESS COMPARISON
# -------------------------------------------------------------
fig, ax = plt.subplots(figsize=(3.4, 2.3), dpi=300)
corr_vals = [64.6, 72.6, 72.3]
bars = ax.bar([0, 1, 2], corr_vals, width=0.55, color=[COLOR_A, COLOR_B, COLOR_C], edgecolor='black', linewidth=0.6)

for bar in bars:
    yval = bar.get_height()
    ax.text(bar.get_x() + bar.get_width()/2.0, yval + 1.5, f"{yval:.1f}%", ha='center', va='bottom', fontsize=8, fontweight='bold', color='#111111')

ax.set_ylabel('Answer Correctness (%)', fontsize=8.5, labelpad=4)
ax.set_ylim(0, 90)
ax.set_xticks([0, 1, 2])
ax.set_xticklabels(systems, fontsize=7.5)
ax.tick_params(axis='y', labelsize=8)
ax.grid(axis='y', linestyle='--', alpha=0.5, linewidth=0.5)
ax.set_axisbelow(True)
fig3_path = os.path.join(FIG_DIR, "fig3_answer_correctness.png")
fig.savefig(fig3_path, dpi=300, bbox_inches='tight')
plt.close(fig)
print(f"Generated {fig3_path}")

# -------------------------------------------------------------
# FIG 4: CITATION PRECISION COMPARISON
# -------------------------------------------------------------
fig, ax = plt.subplots(figsize=(3.4, 2.3), dpi=300)
prec_vals = [30.0, 48.0, 58.0]
bars = ax.bar([0, 1, 2], prec_vals, width=0.55, color=[COLOR_A, COLOR_B, COLOR_C], edgecolor='black', linewidth=0.6)

for bar in bars:
    yval = bar.get_height()
    ax.text(bar.get_x() + bar.get_width()/2.0, yval + 1.5, f"{yval:.1f}%", ha='center', va='bottom', fontsize=8, fontweight='bold', color='#111111')

ax.set_ylabel('Citation Precision (%)', fontsize=8.5, labelpad=4)
ax.set_ylim(0, 75)
ax.set_xticks([0, 1, 2])
ax.set_xticklabels(systems, fontsize=7.5)
ax.tick_params(axis='y', labelsize=8)
ax.grid(axis='y', linestyle='--', alpha=0.5, linewidth=0.5)
ax.set_axisbelow(True)
fig4_path = os.path.join(FIG_DIR, "fig4_citation_precision.png")
fig.savefig(fig4_path, dpi=300, bbox_inches='tight')
plt.close(fig)
print(f"Generated {fig4_path}")

# -------------------------------------------------------------
# FIG 5: CONFLICT DETECTION F1 COMPARISON
# -------------------------------------------------------------
fig, ax = plt.subplots(figsize=(3.4, 2.3), dpi=300)
f1_vals = [0.0, 0.0, 100.0]
bars = ax.bar([0, 1, 2], f1_vals, width=0.55, color=[COLOR_A, COLOR_B, COLOR_C], edgecolor='black', linewidth=0.6)

for bar in bars:
    yval = bar.get_height()
    ax.text(bar.get_x() + bar.get_width()/2.0, yval + 1.5, f"{yval:.1f}%", ha='center', va='bottom', fontsize=8, fontweight='bold', color='#111111')

ax.set_ylabel('Conflict Detection F1 (%)', fontsize=8.5, labelpad=4)
ax.set_ylim(0, 115)
ax.set_xticks([0, 1, 2])
ax.set_xticklabels(systems, fontsize=7.5)
ax.tick_params(axis='y', labelsize=8)
ax.grid(axis='y', linestyle='--', alpha=0.5, linewidth=0.5)
ax.set_axisbelow(True)
fig5_path = os.path.join(FIG_DIR, "fig5_conflict_f1.png")
fig.savefig(fig5_path, dpi=300, bbox_inches='tight')
plt.close(fig)
print(f"Generated {fig5_path}")

# -------------------------------------------------------------
# FIG 6: ABLATION STUDY (GROUPED BAR CHART)
# -------------------------------------------------------------
configs = ['C0\n(Ref)', 'C1\n(-Page)', 'C2\n(-TOC)', 'C3\n(-RRF)', 'C4\n(-Cite)', 'C5\n(-Conf)']
metrics = {
    'Answer Correctness': [56.7, 24.5, 27.4, 27.0, 26.5, 28.6],
    'Faithfulness': [59.7, 0.0, 5.6, 5.6, 100.0, 8.3],
    'Retrieval Recall': [96.0, 94.0, 96.0, 86.0, 96.0, 96.0],
    'Conflict F1': [100.0, 100.0, 100.0, 100.0, 100.0, 0.0]
}

x = np.arange(len(configs))
width = 0.18

fig, ax = plt.subplots(figsize=(3.47, 2.7), dpi=300)

colors_metrics = ['#204060', '#3b82a6', '#5c946e', '#d97736']
rects1 = ax.bar(x - 1.5*width, metrics['Answer Correctness'], width, label='Ans. Corr.', color=colors_metrics[0], edgecolor='black', linewidth=0.5)
rects2 = ax.bar(x - 0.5*width, metrics['Faithfulness'], width, label='Faithfulness', color=colors_metrics[1], edgecolor='black', linewidth=0.5)
rects3 = ax.bar(x + 0.5*width, metrics['Retrieval Recall'], width, label='Ret. Recall', color=colors_metrics[2], edgecolor='black', linewidth=0.5)
rects4 = ax.bar(x + 1.5*width, metrics['Conflict F1'], width, label='Conflict F1', color=colors_metrics[3], edgecolor='black', linewidth=0.5)

ax.set_ylabel('Score (%)', fontsize=8.5, labelpad=4)
ax.set_ylim(0, 115)
ax.set_xticks(x)
ax.set_xticklabels(configs, fontsize=7.5)
ax.tick_params(axis='y', labelsize=8)
ax.legend(loc='lower center', bbox_to_anchor=(0.5, 1.02), ncol=2, fontsize=7.0, frameon=True, edgecolor='#cccccc', facecolor='#fafafa')
ax.grid(axis='y', linestyle='--', alpha=0.5, linewidth=0.5)
ax.set_axisbelow(True)
fig6_path = os.path.join(FIG_DIR, "fig6_ablation_study.png")
fig.savefig(fig6_path, dpi=300, bbox_inches='tight')
plt.close(fig)
print(f"Generated {fig6_path}")
