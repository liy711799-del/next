# PyTorch 神经网络架构代码 — {MODEL_NAME}
# ==========================================
# 自动生成: 由 Phase 4 (model_selection) Workflow 05 生成
# 任务类型: {TASK_TYPE}
# 数据规模: N={N_SAMPLES}
# 架构规模: {ARCH_SCALE}
#
# 设计依据:
# - data_profile_report: {DATA_PROFILE_REF}
# - correlation_report: {CORRELATION_REF}
# - baseline_report: 可学性评分 {LEARNABILITY_SCORE}/100
# - fe_report: 预期特征数 [{P_MIN}, {P_MAX}]

import torch
import torch.nn as nn
import torch.nn.functional as F

# ============================================================
# 架构元数据
# ============================================================
ARCHITECTURE_META = {
    "model_name": "{MODEL_NAME}",
    "architecture_type": "{ARCH_TYPE}",
    "task_type": "{TASK_TYPE}",
    "input_dim": {INPUT_DIM},
    "seq_len": {SEQ_LEN},
    "hidden_dims": {HIDDEN_DIMS},
    "output_dim": {OUTPUT_DIM},
    "num_layers": {NUM_LAYERS},
    "activation": "{ACTIVATION}",
    "normalization": "{NORMALIZATION}",
    "dropout_rate": {DROPOUT_RATE},
    "total_parameters": {TOTAL_PARAMS},
    "data_scale": "N={N_SAMPLES}",
}


# ============================================================
# {ARCH_TYPE} 网络架构定义
# ============================================================

{NETWORK_CLASS_DEFINITION}


# ============================================================
# 模型工厂函数（供 Phase 6 调用）
# ============================================================

def build_{MODEL_NAME}_model(
    input_dim={INPUT_DIM},
    output_dim={OUTPUT_DIM},
    hidden_dims={HIDDEN_DIMS},
    dropout_rate={DROPOUT_RATE},
    **kwargs
):
    """
    构建 {MODEL_NAME} 模型实例。

    参数:
        input_dim: 输入特征维度
        output_dim: 输出维度（分类=类别数，回归=1）
        hidden_dims: 隐藏层维度列表
        dropout_rate: Dropout 率
        **kwargs: 其他架构特定参数

    返回:
        nn.Module 模型实例
    """
    model = {NETWORK_CLASS_NAME}(
        input_dim=input_dim,
        output_dim=output_dim,
        hidden_dims=hidden_dims,
        dropout_rate=dropout_rate,
        **kwargs
    )

    # Kaiming 初始化（适用于 ReLU 激活）
    def _init_weights(m):
        if isinstance(m, nn.Linear):
            nn.init.kaiming_normal_(m.weight, nonlinearity='relu')
            if m.bias is not None:
                nn.init.zeros_(m.bias)
        elif isinstance(m, nn.BatchNorm1d):
            nn.init.ones_(m.weight)
            nn.init.zeros_(m.bias)
        elif isinstance(m, nn.LSTM):
            for name, param in m.named_parameters():
                if 'weight_ih' in name:
                    nn.init.xavier_uniform_(param)
                elif 'weight_hh' in name:
                    nn.init.orthogonal_(param)
                elif 'bias' in name:
                    nn.init.zeros_(param)

    model.apply(_init_weights)

    return model


def count_parameters(model):
    """统计模型可训练参数总量"""
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


if __name__ == "__main__":
    # 快速验证
    model = build_{MODEL_NAME}_model()
    n_params = count_parameters(model)
    print(f"模型: {ARCHITECTURE_META['model_name']}")
    print(f"架构类型: {ARCHITECTURE_META['architecture_type']}")
    print(f"输入维度: {ARCHITECTURE_META['input_dim']}")
    print(f"输出维度: {ARCHITECTURE_META['output_dim']}")
    print(f"总参数量: {n_params:,}")

    # 前向传播测试
    batch_size = 4
    dummy_input = torch.randn(batch_size, ARCHITECTURE_META['input_dim'])
    output = model(dummy_input)
    print(f"前向传播测试通过: input={dummy_input.shape} → output={output.shape}")
