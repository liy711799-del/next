version: "1.0"
project_name: "${project_name}"
task_type: "${task_type}"
target_column: "${target_column}"
random_seed: 42
data_sha256: "${data_sha256}"

raw_features:
  numeric: []
  categorical: []
  datetime: []
  to_drop: []

missing_value_strategy:
  # 格式: column: strategy (mean/median/mode/knn/drop)
  # 缺失率 < 5%: mean/median
  # 缺失率 5-30%: knn
  # 缺失率 > 30%: drop

outlier_strategy:
  method: "iqr"  # iqr / zscore / winsorize / none
  iqr_multiplier: 1.5
  winsorize_limits: [0.01, 0.99]

transformations:
  # 格式: column: method (log1p/box-cox/yeo-johnson/none)
  # 偏态 > 1.0: log1p 或 box-cox

encoding:
  # 格式: column: method (one-hot/target/ordinal/frequency)
  # 类别数 < 10: one-hot
  # 类别数 10-50: target (with CV to prevent leakage)
  # 类别数 > 50: frequency

engineered_features:
  # 通用
  - name: "${feature_name}"
    type: "ratio"  # ratio / difference / polynomial
    source: ["col_a", "col_b"]
    params: {}

  # 时序（如适用）
  # - name: "lag_${n}"
  #   type: "lag"
  #   source: ["col"]
  #   params: {lag: n}
  # - name: "rolling_mean_${w}"
  #   type: "rolling"
  #   source: ["col"]
  #   params: {window: w, stat: "mean"}

feature_selection:
  method: "ensemble_vote"  # ensemble_vote / filter / wrapper / embedded
  vote_threshold: 2  # 至少 N 种方法认可
  filter:
    variance_threshold: 0.01
    correlation_threshold: 0.95
    mi_threshold: 0.01
  embedded:
    model: "lightgbm"
    importance_threshold: 0.01

split_strategy:
  method: "stratified"  # stratified / time_series / random
  ratios: [0.70, 0.15, 0.15]  # train / val / test
  seed: 42

scaler: "robust_scaler"  # standard / robust / minmax / none

# 类别不平衡处理（如适用）
class_imbalance:
  detected: false
  strategy: "none"  # smote / class_weight / undersample / oversample
  minority_ratio: 0.0

# 泄露防护
leakage_protection:
  target_encoding_cv: true  # Target Encoding 必须用 CV 防泄漏
  time_series_forward_leak: true  # 时序特征仅使用 t 及之前信息
  fit_only_on_train: true  # 所有预处理仅 fit 训练集
