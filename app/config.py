# -*- coding: utf-8 -*-
"""全局常量、阈值与默认开关。

设计原则：所有"魔法数字"集中在此，核心层只依赖常量，便于回归对照。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, Tuple

from app.version import VERSION

# ---------- 路径 ----------
BASE_DIR: Path = Path(__file__).resolve().parent.parent
LOG_DIR: Path = BASE_DIR / "logs"
LOG_FILE: Path = LOG_DIR / "bomstudio.log"
MAX_LOG_BYTES: int = 1024 * 1024  # 1MB × 3 轮转
LOG_BACKUP_COUNT: int = 3

# ---------- 格式 ----------
SUPPORTED_FORMATS: Tuple[str, ...] = ("xls", "xlsx")
OLE2_MAGIC: bytes = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP_MAGICS: Tuple[bytes, ...] = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
READ_CHUNK: int = 8

# ---------- 位号 ----------
MERGE_THRESHOLD: int = 3          # 连续 >=3 合并区间；恰好 2 个用英文逗号（Q6）
MAX_RANGE_SPAN: int = 10000       # 防止 C1-C99999999 造成内存爆炸
REF_PATTERN: str = r"([A-Za-z]+)(0*\d+)"   # 允许编码式前导零，由使用方判定角色
REF_TOKEN_PATTERN: str = r"([A-Za-z]+)(\d+)"

# ---------- 列推断 ----------
HEADER_SCAN_MAX_ROWS: int = 30
MIN_HEADER_HITS: int = 3
FEATURE_THRESHOLD: float = 0.6   # 内容特征分阈值（L04）
HEADER_ALIAS_CAP: float = 0.2    # 表头别名最多贡献 0.2，绝不作为唯一判据

# 表头别名只作弱提示：中英文、大小写、空格均归一化后匹配。
COLUMN_ALIASES: Dict[str, Tuple[str, ...]] = {
    "SEQ": (
        "序号", "编号", "项号", "序", "No", "NO.", "Item", "ItemNo", "Seq", "Index", "#",
    ),
    "REF_DES": (
        "代号", "位号", "设计位号", "元件位号", "参考标号", "位号名称",
        "RefDes", "Ref", "Reference", "Designator", "Component", "FootprintRef",
    ),
    "CODE": (
        "子件编码", "物料编码", "料号", "编码", "零件号", "元件编号", "物料号",
        "PartNumber", "Part No", "MPN", "PN", "Code", "MaterialCode", "ItemCode",
    ),
    "QTY": (
        "基本用量", "用量", "数量", "位号数", "Qty", "Quantity", "Basic Qty", "BaseQty",
        "Count", "Amount", "Num",
    ),
    "UNIT": ("计量单位", "单位", "Unit", "UOM"),
    # 参数值：Cadence 的 Comment / Value 列，以及中文清单的阻值/容值/感值列。
    "PARAM": (
        "参数", "参数值", "阻值", "容值", "感值", "值", "标称值",
        "Comment", "Value", "Val", "Param", "Parameter",
    ),
    # 封装：只做规格拼接与排序依据，绝不当成子件编码。
    "PACKAGE": (
        "封装", "封装形式", "封装规格", "封装尺寸", "外壳", "外形",
        "Package", "Footprint", "Case", "Body",
    ),
    "NAME": (
        "子件名称", "名称", "物料名称", "品名", "器件名称", "器件类型", "元件类型",
        "类别", "Description", "Name", "Part Name", "LibRef", "Library Ref", "Type",
    ),
    "SPEC": ("子件规格", "规格", "型号", "规格型号", "Spec", "Specification"),
    "NOTE": ("备注", "说明", "注释", "Note", "Remark", "Comment", "Description"),
    "SIDE_HINT": ("面别", "板面", "层面", "Side", "Layer", "Board Side", "Top Bottom"),
    "EXTRA": ("品牌", "供应商", "厂家", "Vendor", "Manufacturer", "Brand"),
}

# 数字列负向排除：序号/编码/单价/坐标/点数虽是数字，但绝不是"用量"。
# 这是 L04 第 2 条硬约束，命中后 qty 分数硬性降权（不是简单加权）。
NEGATIVE_QTY_HEADERS: Tuple[str, ...] = (
    "序号", "编号", "项号", "编码", "料号", "零件号", "单价", "价格", "总价",
    "坐标", "位置", "点数", "序", "No", "Item", "Seq", "Index", "PN", "PartNumber",
    "Code", "Price", "Cost", "X", "Y", "Z", "Center", "Rotation", "Layer", "Pad",
)

# ---------- 行语义 ----------
SIDE_A_PATTERN: str = r"(?:\(|（)?\s*A\s*面\s*(?:\)|）)?|Top\s*Side|Top\s*Layer|顶层|正面"
SIDE_B_PATTERN: str = r"(?:\(|（)?\s*B\s*面\s*(?:\)|）)?|Bottom\s*Side|Bottom\s*Layer|底层|反面"
SIGNATURE_PATTERN: str = r"编制|审核|批准|校核|更改|日期|签名|签字|制表|确认|审批|会签"
META_PATTERN: str = r"VER\s*\d|版本|第\s*\d+\s*页|Page\s*\d+|共\s*\d+\s*页|测试文件|synthetic|QA"
PCB_LAYER_PATTERN: str = r"四层板|多层板|双层板|线路板|Top|Bottom|顶层|底层"
TITLE_HINT_PATTERN: str = r"材料清单|BOM|清单|List"

# ---------- 输出 ----------
OUTPUT_SUFFIX: str = "_整理_v1.xlsx"
DEFAULT_OUTPUT_DIR: str = os.environ.get(
    "BOMSTUDIO_OUTPUT_DIR",
    r"E:\Users\Administrator\Desktop\opencode\Workplace\输出文件\P001_BOMStudio\v1.3.0",
)
# v1.3.0：D 列基本用量公式所需的隐藏补偿列（可见列仍严格 8 列）。
HIDDEN_COMPENSATION_COLUMN: str = "I"
HIDDEN_COMPENSATION_HEADER: str = "补偿(隐藏)"
STANDARD_HEADERS: Tuple[str, ...] = (
    "面别", "序号", "代号", "子件编码", "计量单位", "子件名称", "子件规格", "备注", "基本用量",
)
# v1.1 标准输出：严格 8 列、无面别、基本用量排第 4 且为整数（对齐规范清单样本）。
# 保留 STANDARD_HEADERS 仅为兼容 v1.0 公式增强版与既有回归测试。
V11_HEADERS: Tuple[str, ...] = (
    "序号", "代号", "子件编码", "基本用量", "计量单位", "子件名称", "子件规格", "备注",
)
# v1.1 输出中需要在主供+其替代料之间纵向合并的列（1-based 列号）：序号/代号/基本用量/计量单位。
V11_MERGE_COLUMNS: Tuple[int, ...] = (1, 2, 4, 5)
FORMULA_HEADERS: Tuple[str, ...] = (
    "位号数-令牌", "区间补偿", "位号数(校验值)", "用量校验", "变更哨兵", "代号原值(隐藏)",
)
SHEET_NAME: str = "整理结果"
FIRST_DATA_ROW: int = 4  # 表头在第 3 行，数据从第 4 行开始（ARCH §4.3C）

# ---------- 公式增强版列字母（严格对齐 ARCH §4.3C） ----------
FORMULA_COLUMNS: Dict[str, str] = {
    "side": "A",
    "seq": "B",
    "refdes": "C",
    "code": "D",
    "unit": "E",
    "name": "F",
    "spec": "G",
    "note": "H",
    "qty": "I",
    "tokens": "J",
    "compensation": "K",
    "check": "L",
    "qty_check": "M",
    "sentinel": "N",
    "original": "O",
}
APP_NAME: str = "BOM Studio"
APP_VERSION: str = VERSION
