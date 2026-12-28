"""补充 12 款演示产品（id 13~24），共 24 款，便于分页测试。

用法：uv run python scripts/add_extra_products.py
"""

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import asyncpg
from app.core.config import settings

PRODUCTS = [
    # ---------------- 重疾险 ----------------
    (13, "达尔文12号重大疾病保险（青少年版）", "复星联合优选K重疾险(达尔文12号)条款.pdf", "critical_illness",
     "复星联合健康保险", "/images/products/2.png",
     "120种重疾+30种中症+45种轻症，青少年保障方案灵活可选。", 580.00, 4980.00, "28天-35周岁（1-4类职业）",
     ["120种重疾", "青少年保障", "可选责任丰富"]),
    (14, "复星联合医联有盟重疾险（尊享版）", "复星联合医联有盟重疾险条款.pdf", "critical_illness",
     "复星联合健康保险", "/images/products/3.png",
     "重疾保障产品，含主险及长期医疗附加保障。", 3280.00, 5280.00, "18-59周岁（1-4类职业）",
     ["重疾保障", "可附加医疗", "尊享版本"]),
    (15, "达尔文宝贝计划12号（少儿升级版）", "信美相互星辰守护B款少儿重疾险条款.pdf", "critical_illness",
     "信美人寿相互保险社", "/images/products/1.png",
     "117种重疾+28种中症+45种轻症，少儿重疾保障灵活。", 299.00, 2580.00, "0-17周岁",
     ["117种重疾", "少儿保障", "可选投保人豁免"]),
    # ---------------- 医疗险 ----------------
    (16, "复星联合星相守2号长期医疗险（家庭版）", "复星联合优选二号长期住院医疗险(星相守2号)条款.pdf", "medical",
     "复星联合健康保险", "/images/products/4.png",
     "免赔额灵活可选，保证续保20年特需，外购药不限清单。", 158.00, 3805.00, "1-55周岁（1-4类职业）",
     ["长期医疗", "家庭共享", "0免赔可选"]),
    (17, "众安尊享e生百万医疗险2026（尊享版）", "众安尊享e生百万医疗险2026版条款.pdf", "medical",
     "众安保险", "/images/products/6.png",
     "百万医疗险产品，覆盖住院、特殊门诊等医疗责任。", 268.00, 1520.00, "30天-70周岁（1-6类职业）",
     ["百万医疗", "医疗保障", "尊享版本"]),
    (18, "复星联合星相守2号长期医疗险（少儿版）", "复星联合优选二号长期住院医疗险(星相守2号)条款.pdf", "medical",
     "复星联合健康保险", "/images/products/4.png",
     "免赔额灵活可选，保证续保20年特需，外购药不限清单。", 128.00, 2805.00, "1-17周岁（1-4类职业）",
     ["长期医疗", "少儿保障", "家庭保障"]),
    # ---------------- 寿险 ----------------
    (19, "中英人寿福满佳C款（尊享版）", "中英人寿福满佳C款(悦享版)终身寿险分红型条款.pdf", "life",
     "中英人寿", "/images/products/7.png",
     "成长型分红险，更高预期收益。", 12000.00, None, "30天-57周岁（1-6类职业）",
     ["终身寿险", "分红型", "尊享版本"]),
    (20, "太保福有余2025（庆典版）", "太平洋福有余2025终身寿险分红型条款.pdf", "life",
     "太平洋人寿", "/images/products/8.png",
     "终身寿险分红型产品。", 6000.00, None, "5天-68周岁（1-6类职业）",
     ["终身寿险", "分红型", "庆典版本"]),
    (21, "新华人寿E增福优享版（升级版）", "新华人寿E增福优享版终身寿险互联网条款.pdf", "life",
     "新华人寿", "/images/products/9.png",
     "互联网终身寿险产品。", 12000.00, None, "0-70周岁（1-6类职业）",
     ["终身寿险", "互联网产品", "升级版本"]),
    # ---------------- 意外险 ----------------
    (22, "太平洋小蜜蜂6号综合意外险（尊享版）", "太平洋小蜜蜂6号综合意外险条款.pdf", "accident",
     "太平洋财险", "/images/products/10.png",
     "综合意外险，含意外伤害及可选附加医疗、猝死责任。", 150.00, 328.00, "18-50周岁（1-3类职业）",
     ["综合意外", "意外医疗", "尊享版本"]),
    (23, "太平洋小蜜蜂6号玫瑰版综合意外险（升级版）", "太平洋小蜜蜂6号综合意外险条款.pdf", "accident",
     "太平洋财险", "/images/products/11.png",
     "女性场景综合意外险，与标准版共享基础条款。", 179.00, 459.00, "18-50周岁（1-3类职业）",
     ["综合意外", "女性场景", "共享条款"]),
    (24, "人保小学童2号Pro学平险（升级版）", "人保小学童2号Pro学平险学生幼儿意外伤害条款.pdf", "accident",
     "中国人保财险", "/images/products/12.png",
     "学生幼儿综合保障，含意外、住院、重疾等附加责任。", 258.00, 358.00, "3-24周岁",
     ["学平险", "意外保障", "住院医疗", "重疾附加"]),
]


async def main() -> None:
    conn = await asyncpg.connect(settings.db.url.replace("postgresql+asyncpg", "postgresql"))
    try:
        for p in PRODUCTS:
            await conn.execute(
                """
                INSERT INTO products
                    (id, name, clause_name, category, insurer, image_url,
                     description, min_premium, max_premium, target_group, highlights)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
                ON CONFLICT (id) DO NOTHING
                """,
                p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9],
                p[10],
            )
        await conn.execute(
            "SELECT setval(pg_get_serial_sequence('products','id'), 24, true)"
        )
        total = await conn.fetchval("SELECT count(*) FROM products")
    finally:
        await conn.close()
    print("已补充 12 款产品，当前产品总数:", total)


if __name__ == "__main__":
    asyncio.run(main())
