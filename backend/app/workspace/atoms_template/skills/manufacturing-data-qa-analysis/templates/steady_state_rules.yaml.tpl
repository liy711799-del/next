# 稳态规则模板 (Steady State / On-stream Rules)
# 输出物：可复现的“在产稳态（On-stream）”判据（阈值需结合数据分布校准）

meta:
  system_name: "${SYSTEM_NAME}"
  time_col: "${TIME_COL}"
  sampling_minutes: ${SAMPLING_MINUTES}
  continuous_gap_minutes: ${CONTINUOUS_GAP_MINUTES}

on_stream:
  # 在产判据（强制，建议以进料/负荷为主）
  running_conditions:
    - id: "RUN001"
      expression: "${FEED_TAG} > ${FEED_MIN}"
      reason: "On-stream: feed/load above minimum threshold"
    - id: "RUN002"
      expression: "${STEAM_TAG} > ${STEAM_MIN}"
      reason: "Optional supporting evidence (utility consumption)"
  combine: "AND" # AND / OR（建议：以进料为主；辅助证据可 OR 或不启用）

transition_exclusion:
  enabled: true
  window_minutes: ${TRANSITION_WINDOW_MINUTES}
  # 在 on_stream 状态切换点附近剔除过渡段（避免刚开车/刚停车瞬态）
  nan_policy: "${NAN_POLICY}" # off / abnormal / skip

optional_deep_steady_state:
  enabled: false
  # 可选：仅当业务需要“深稳态/波动小”时启用（例如用于机理建模/回归）
  window_minutes: ${DEEP_STEADY_WINDOW_MINUTES}
  criteria:
    - id: "DSS001"
      type: "std_over_mean"
      field: "${KEY_TEMP_TAG}"
      max_cv: ${TEMP_MAX_CV}
      reason: "Optional: key temperature variability filter"
    - id: "DSS002"
      type: "std_over_mean"
      field: "${KEY_PRESS_TAG}"
      max_cv: ${PRESS_MAX_CV}
      reason: "Optional: key pressure variability filter"
