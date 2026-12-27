"""
init_park_data.py —— 公园绿地管理信息系统（接入小组共用 MiniDB 引擎）

共 10 张表，覆盖武汉各城区；其中 5 类空间要素：
1.  park        公园（点 POINT，空间）
2.  green_plot 绿地地块（面 POLYGON，空间）
3.  species     植物种类
4.  plant_record 栽植台账（M:N）
5.  staff       养护人员
6.  maintenance 养护记录
7.  inspection  巡查记录
8.  water_body  景观水体（面 POLYGON，空间）
9.  trail       园路步道（线 LINESTRING，空间）
10. facility    园林设施（点 POINT，空间）

外键取值均在被参照表中存在。
"""

import os
import random
import shutil
import sys
from datetime import date, timedelta

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from minidb import Database

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "park_data")

# 固定随机种子，保证每次初始化数据一致
rng = random.Random(20260427)


def _poly_wkt(pts) -> str:
    ring = list(pts)
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    return "POLYGON((" + ", ".join(f"{x} {y}" for x, y in ring) + "))"


def _line_wkt(pts) -> str:
    return "LINESTRING(" + ", ".join(f"{x} {y}" for x, y in pts) + ")"


def _jitter(x: float, y: float, dx: float = 0.005, dy: float = 0.004):
    return x + rng.uniform(-dx, dx), y + rng.uniform(-dy, dy)


def _rect_poly(cx: float, cy: float, hw: float = 0.0022, hh: float = 0.0018):
    return [(cx - hw, cy - hh), (cx + hw, cy - hh), (cx + hw, cy + hh), (cx - hw, cy + hh)]


# ------------------------- 基础档案数据 -------------------------

PARKS = [
    {"park_id": "P01", "name": "洪山公园", "district": "洪山区", "address": "洪山区珞喻路100号", "level": "综合公园", "area": 32000, "build_date": "1998-05-01", "open_hours": "06:00-22:00", "ticket_price": 0, "phone": "027-87650001", "manager_id": "S01", "green_ratio": 0.72, "x": 114.3035, "y": 30.5065},
    {"park_id": "P02", "name": "南湖公园", "district": "洪山区", "address": "洪山区南湖路28号", "level": "社区公园", "area": 28000, "build_date": "2005-10-01", "open_hours": "06:00-21:30", "ticket_price": 0, "phone": "027-87650002", "manager_id": "S02", "green_ratio": 0.68, "x": 114.3065, "y": 30.5235},
    {"park_id": "P03", "name": "东湖绿道示范区", "district": "洪山区", "address": "东湖风景区绿道段", "level": "专类公园", "area": 56000, "build_date": "2012-04-20", "open_hours": "全天开放", "ticket_price": 0, "phone": "027-87650003", "manager_id": "S01", "green_ratio": 0.81, "x": 114.3185, "y": 30.5095},
    {"park_id": "P04", "name": "沙湖公园", "district": "武昌区", "address": "武昌区沙湖大道特1号", "level": "综合公园", "area": 41000, "build_date": "2014-06-18", "open_hours": "06:00-22:00", "ticket_price": 0, "phone": "027-87650004", "manager_id": "S02", "green_ratio": 0.74, "x": 114.3355, "y": 30.5620},
    {"park_id": "P05", "name": "解放公园", "district": "江岸区", "address": "江岸区解放大道1861号", "level": "综合公园", "area": 46000, "build_date": "1955-07-01", "open_hours": "06:00-21:30", "ticket_price": 0, "phone": "027-87650005", "manager_id": "S01", "green_ratio": 0.76, "x": 114.3020, "y": 30.6120},
    {"park_id": "P06", "name": "中山公园", "district": "江汉区", "address": "江汉区解放大道1265号", "level": "综合公园", "area": 33000, "build_date": "1928-08-01", "open_hours": "06:00-21:30", "ticket_price": 0, "phone": "027-87650006", "manager_id": "S02", "green_ratio": 0.70, "x": 114.2730, "y": 30.5850},
    {"park_id": "P07", "name": "紫阳公园", "district": "武昌区", "address": "武昌区复兴路26号", "level": "社区公园", "area": 21000, "build_date": "1952-05-01", "open_hours": "06:30-21:00", "ticket_price": 0, "phone": "027-87650007", "manager_id": "S01", "green_ratio": 0.69, "x": 114.3130, "y": 30.5480},
    {"park_id": "P08", "name": "青山公园", "district": "青山区", "address": "青山区和平大道1546号", "level": "综合公园", "area": 38000, "build_date": "1985-10-01", "open_hours": "06:00-22:00", "ticket_price": 0, "phone": "027-87650008", "manager_id": "S02", "green_ratio": 0.73, "x": 114.4320, "y": 30.6430},
    {"park_id": "P09", "name": "汉阳公园", "district": "汉阳区", "address": "汉阳区汉阳大道74号", "level": "社区公园", "area": 18000, "build_date": "1957-04-01", "open_hours": "06:30-21:00", "ticket_price": 0, "phone": "027-87650009", "manager_id": "S01", "green_ratio": 0.66, "x": 114.2650, "y": 30.5520},
    {"park_id": "P10", "name": "墨水湖公园", "district": "汉阳区", "address": "汉阳区墨水湖北路", "level": "综合公园", "area": 52000, "build_date": "2010-09-01", "open_hours": "全天开放", "ticket_price": 0, "phone": "027-87650010", "manager_id": "S02", "green_ratio": 0.78, "x": 114.2850, "y": 30.5250},
    {"park_id": "P11", "name": "硚口公园", "district": "硚口区", "address": "硚口区硚口路105号", "level": "社区公园", "area": 16000, "build_date": "1956-06-01", "open_hours": "06:30-21:00", "ticket_price": 0, "phone": "027-87650011", "manager_id": "S01", "green_ratio": 0.65, "x": 114.2620, "y": 30.5720},
    {"park_id": "P12", "name": "堤角公园", "district": "江岸区", "address": "江岸区解放大道2060号", "level": "专类公园", "area": 24000, "build_date": "2001-05-01", "open_hours": "06:00-21:30", "ticket_price": 0, "phone": "027-87650012", "manager_id": "S02", "green_ratio": 0.71, "x": 114.3250, "y": 30.6650},
    {"park_id": "P13", "name": "和平公园", "district": "青山区", "address": "青山区和平大道1284号", "level": "社区公园", "area": 29000, "build_date": "1990-10-01", "open_hours": "06:00-21:30", "ticket_price": 0, "phone": "027-87650013", "manager_id": "S01", "green_ratio": 0.69, "x": 114.3850, "y": 30.6300},
    {"park_id": "P14", "name": "戴家湖公园", "district": "洪山区", "address": "洪山区建设大道戴家湖", "level": "专类公园", "area": 35000, "build_date": "2015-07-01", "open_hours": "全天开放", "ticket_price": 0, "phone": "027-87650014", "manager_id": "S02", "green_ratio": 0.75, "x": 114.4050, "y": 30.6250},
    {"park_id": "P15", "name": "后襄河公园", "district": "江汉区", "address": "江汉区后襄河北路", "level": "社区公园", "area": 20000, "build_date": "2008-04-01", "open_hours": "06:30-21:00", "ticket_price": 0, "phone": "027-87650015", "manager_id": "S01", "green_ratio": 0.67, "x": 114.2620, "y": 30.6000},
    {"park_id": "P16", "name": "金银湖公园", "district": "东西湖区", "address": "东西湖区金银湖路", "level": "综合公园", "area": 60000, "build_date": "2013-05-01", "open_hours": "全天开放", "ticket_price": 0, "phone": "027-87650016", "manager_id": "S02", "green_ratio": 0.80, "x": 114.1500, "y": 30.6700},
]

STAFF = [
    {"staff_id": "S01", "name": "王敏", "gender": "女", "age": 42, "phone": "13807100001", "post": "园长", "team": "管理组", "hire_date": "2010-03-01", "salary": 8500, "cert": "园林高级工程师"},
    {"staff_id": "S02", "name": "李强", "gender": "男", "age": 39, "phone": "13807100002", "post": "副园长", "team": "管理组", "hire_date": "2012-07-15", "salary": 7600, "cert": "园林工程师"},
    {"staff_id": "S03", "name": "赵芳", "gender": "女", "age": 35, "phone": "13807100003", "post": "园艺工", "team": "养护一组", "hire_date": "2016-04-10", "salary": 4800, "cert": "绿化工上岗证"},
    {"staff_id": "S04", "name": "陈杰", "gender": "男", "age": 31, "phone": "13807100004", "post": "巡查员", "team": "巡查组", "hire_date": "2018-09-01", "salary": 4500, "cert": "安全员证"},
    {"staff_id": "S05", "name": "刘伟", "gender": "男", "age": 44, "phone": "13807100005", "post": "园艺工", "team": "养护一组", "hire_date": "2014-05-20", "salary": 4900, "cert": "绿化工上岗证"},
    {"staff_id": "S06", "name": "张丽", "gender": "女", "age": 28, "phone": "13807100006", "post": "园艺工", "team": "养护二组", "hire_date": "2020-03-08", "salary": 4600, "cert": "花卉工上岗证"},
    {"staff_id": "S07", "name": "杨涛", "gender": "男", "age": 37, "phone": "13807100007", "post": "绿化工", "team": "养护二组", "hire_date": "2015-11-12", "salary": 4700, "cert": "绿化工上岗证"},
    {"staff_id": "S08", "name": "黄静", "gender": "女", "age": 29, "phone": "13807100008", "post": "园艺工", "team": "养护三组", "hire_date": "2019-06-18", "salary": 4650, "cert": "花卉工上岗证"},
    {"staff_id": "S09", "name": "周涛", "gender": "男", "age": 41, "phone": "13807100009", "post": "绿化工", "team": "养护三组", "hire_date": "2013-08-05", "salary": 4750, "cert": "绿化工上岗证"},
    {"staff_id": "S10", "name": "吴丽", "gender": "女", "age": 33, "phone": "13807100010", "post": "巡查员", "team": "巡查组", "hire_date": "2017-04-22", "salary": 4500, "cert": "安全员证"},
    {"staff_id": "S11", "name": "郑军", "gender": "男", "age": 36, "phone": "13807100011", "post": "园艺工", "team": "养护一组", "hire_date": "2016-09-30", "salary": 4850, "cert": "绿化工上岗证"},
    {"staff_id": "S12", "name": "孙倩", "gender": "女", "age": 26, "phone": "13807100012", "post": "绿化工", "team": "养护二组", "hire_date": "2021-03-15", "salary": 4400, "cert": "绿化工上岗证"},
    {"staff_id": "S13", "name": "冯磊", "gender": "男", "age": 30, "phone": "13807100013", "post": "园艺工", "team": "养护三组", "hire_date": "2019-10-08", "salary": 4600, "cert": "花卉工上岗证"},
    {"staff_id": "S14", "name": "褚燕", "gender": "女", "age": 38, "phone": "13807100014", "post": "绿化工", "team": "养护一组", "hire_date": "2015-05-19", "salary": 4700, "cert": "绿化工上岗证"},
    {"staff_id": "S15", "name": "卫东", "gender": "男", "age": 45, "phone": "13807100015", "post": "园艺工", "team": "养护二组", "hire_date": "2012-04-11", "salary": 4950, "cert": "绿化工上岗证"},
    {"staff_id": "S16", "name": "蒋琳", "gender": "女", "age": 27, "phone": "13807100016", "post": "绿化工", "team": "养护三组", "hire_date": "2021-07-01", "salary": 4450, "cert": "绿化工上岗证"},
    {"staff_id": "S17", "name": "沈鹏", "gender": "男", "age": 32, "phone": "13807100017", "post": "巡查员", "team": "巡查组", "hire_date": "2018-12-03", "salary": 4550, "cert": "安全员证"},
    {"staff_id": "S18", "name": "韩雪", "gender": "女", "age": 34, "phone": "13807100018", "post": "园艺工", "team": "养护一组", "hire_date": "2017-08-26", "salary": 4700, "cert": "花卉工上岗证"},
    {"staff_id": "S19", "name": "杨柳", "gender": "女", "age": 25, "phone": "13807100019", "post": "绿化工", "team": "养护二组", "hire_date": "2022-02-14", "salary": 4300, "cert": "绿化工上岗证"},
    {"staff_id": "S20", "name": "朱晨", "gender": "男", "age": 39, "phone": "13807100020", "post": "绿化工", "team": "养护三组", "hire_date": "2014-10-20", "salary": 4750, "cert": "绿化工上岗证"},
    {"staff_id": "S21", "name": "秦勇", "gender": "男", "age": 33, "phone": "13807100021", "post": "园艺工", "team": "养护一组", "hire_date": "2018-05-16", "salary": 4600, "cert": "绿化工上岗证"},
    {"staff_id": "S22", "name": "尤静", "gender": "女", "age": 29, "phone": "13807100022", "post": "花卉工", "team": "养护二组", "hire_date": "2020-09-07", "salary": 4550, "cert": "花卉工上岗证"},
    {"staff_id": "S23", "name": "许刚", "gender": "男", "age": 40, "phone": "13807100023", "post": "绿化工", "team": "养护三组", "hire_date": "2013-06-25", "salary": 4700, "cert": "绿化工上岗证"},
    {"staff_id": "S24", "name": "何娟", "gender": "女", "age": 31, "phone": "13807100024", "post": "园艺工", "team": "养护一组", "hire_date": "2019-04-30", "salary": 4600, "cert": "绿化工上岗证"},
    {"staff_id": "S25", "name": "吕鑫", "gender": "男", "age": 27, "phone": "13807100025", "post": "绿化工", "team": "养护二组", "hire_date": "2022-05-09", "salary": 4350, "cert": "绿化工上岗证"},
    {"staff_id": "S26", "name": "施丹", "gender": "女", "age": 36, "phone": "13807100026", "post": "花卉工", "team": "养护三组", "hire_date": "2016-11-18", "salary": 4700, "cert": "花卉工上岗证"},
    {"staff_id": "S27", "name": "孔辉", "gender": "男", "age": 43, "phone": "13807100027", "post": "巡查员", "team": "巡查组", "hire_date": "2011-03-28", "salary": 4800, "cert": "安全员证"},
    {"staff_id": "S28", "name": "曹颖", "gender": "女", "age": 28, "phone": "13807100028", "post": "园艺工", "team": "养护一组", "hire_date": "2021-06-11", "salary": 4450, "cert": "花卉工上岗证"},
    {"staff_id": "S29", "name": "严明", "gender": "男", "age": 35, "phone": "13807100029", "post": "绿化工", "team": "养护二组", "hire_date": "2017-10-22", "salary": 4650, "cert": "绿化工上岗证"},
    {"staff_id": "S30", "name": "华罗庚", "gender": "男", "age": 30, "phone": "13807100030", "post": "园艺工", "team": "养护三组", "hire_date": "2020-08-19", "salary": 4550, "cert": "绿化工上岗证"},
]

SPECIES = [
    {"species_id": "SP01", "species_name": "香樟", "latin_name": "Cinnamomum camphora", "category": "乔木", "origin": "中国南方", "flowering_season": "5-6月", "leaf_type": "常绿阔叶", "water_requirement": "中等", "crown_density": 0.85, "survival_rate": 0.98},
    {"species_id": "SP02", "species_name": "桂花", "latin_name": "Osmanthus fragrans", "category": "乔木", "origin": "中国西南", "flowering_season": "9-10月", "leaf_type": "常绿阔叶", "water_requirement": "中等", "crown_density": 0.78, "survival_rate": 0.96},
    {"species_id": "SP03", "species_name": "广玉兰", "latin_name": "Magnolia grandiflora", "category": "乔木", "origin": "北美洲", "flowering_season": "5-6月", "leaf_type": "常绿阔叶", "water_requirement": "中等", "crown_density": 0.80, "survival_rate": 0.95},
    {"species_id": "SP04", "species_name": "雪松", "latin_name": "Cedrus deodara", "category": "乔木", "origin": "喜马拉雅西部", "flowering_season": "10-11月", "leaf_type": "常绿针叶", "water_requirement": "耐旱", "crown_density": 0.72, "survival_rate": 0.94},
    {"species_id": "SP05", "species_name": "水杉", "latin_name": "Metasequoia glyptostroboides", "category": "乔木", "origin": "中国华中", "flowering_season": "2-3月", "leaf_type": "落叶针叶", "water_requirement": "喜湿", "crown_density": 0.68, "survival_rate": 0.93},
    {"species_id": "SP06", "species_name": "栾树", "latin_name": "Koelreuteria paniculata", "category": "乔木", "origin": "中国北部", "flowering_season": "6-8月", "leaf_type": "落叶阔叶", "water_requirement": "耐旱", "crown_density": 0.75, "survival_rate": 0.95},
    {"species_id": "SP07", "species_name": "悬铃木", "latin_name": "Platanus acerifolia", "category": "乔木", "origin": "欧洲", "flowering_season": "4-5月", "leaf_type": "落叶阔叶", "water_requirement": "中等", "crown_density": 0.82, "survival_rate": 0.96},
    {"species_id": "SP08", "species_name": "女贞", "latin_name": "Ligustrum lucidum", "category": "乔木", "origin": "中国长江流域", "flowering_season": "6-7月", "leaf_type": "常绿阔叶", "water_requirement": "中等", "crown_density": 0.76, "survival_rate": 0.97},
    {"species_id": "SP09", "species_name": "朴树", "latin_name": "Celtis sinensis", "category": "乔木", "origin": "中国华东", "flowering_season": "3-4月", "leaf_type": "落叶阔叶", "water_requirement": "耐旱", "crown_density": 0.77, "survival_rate": 0.95},
    {"species_id": "SP10", "species_name": "银杏", "latin_name": "Ginkgo biloba", "category": "乔木", "origin": "中国", "flowering_season": "4-5月", "leaf_type": "落叶阔叶", "water_requirement": "中等", "crown_density": 0.70, "survival_rate": 0.94},
    {"species_id": "SP11", "species_name": "鸡爪槭", "latin_name": "Acer palmatum", "category": "乔木", "origin": "中国华东", "flowering_season": "5月", "leaf_type": "落叶阔叶", "water_requirement": "喜湿", "crown_density": 0.66, "survival_rate": 0.93},
    {"species_id": "SP12", "species_name": "红叶石楠", "latin_name": "Photinia × fraseri", "category": "灌木", "origin": "亚洲东南部", "flowering_season": "4-5月", "leaf_type": "常绿阔叶", "water_requirement": "中等", "crown_density": 0.70, "survival_rate": 0.95},
    {"species_id": "SP13", "species_name": "杜鹃", "latin_name": "Rhododendron simsii", "category": "灌木", "origin": "中国南方", "flowering_season": "4-5月", "leaf_type": "常绿阔叶", "water_requirement": "喜湿", "crown_density": 0.65, "survival_rate": 0.94},
    {"species_id": "SP14", "species_name": "海桐", "latin_name": "Pittosporum tobira", "category": "灌木", "origin": "中国东南沿海", "flowering_season": "5月", "leaf_type": "常绿阔叶", "water_requirement": "耐旱", "crown_density": 0.68, "survival_rate": 0.95},
    {"species_id": "SP15", "species_name": "南天竹", "latin_name": "Nandina domestica", "category": "灌木", "origin": "中国长江流域", "flowering_season": "5-7月", "leaf_type": "常绿阔叶", "water_requirement": "中等", "crown_density": 0.60, "survival_rate": 0.92},
    {"species_id": "SP16", "species_name": "迎春", "latin_name": "Jasminum nudiflorum", "category": "灌木", "origin": "中国北部", "flowering_season": "2-4月", "leaf_type": "落叶阔叶", "water_requirement": "耐旱", "crown_density": 0.58, "survival_rate": 0.91},
    {"species_id": "SP17", "species_name": "连翘", "latin_name": "Forsythia suspensa", "category": "灌木", "origin": "中国中部", "flowering_season": "3-4月", "leaf_type": "落叶阔叶", "water_requirement": "耐旱", "crown_density": 0.59, "survival_rate": 0.92},
    {"species_id": "SP18", "species_name": "马尼拉草", "latin_name": "Zoysia matrella", "category": "草坪", "origin": "东南亚", "flowering_season": "6-7月", "leaf_type": "草本", "water_requirement": "中等", "crown_density": 0.90, "survival_rate": 0.99},
    {"species_id": "SP19", "species_name": "狗牙根", "latin_name": "Cynodon dactylon", "category": "草坪", "origin": "全球温带", "flowering_season": "5-9月", "leaf_type": "草本", "water_requirement": "耐旱", "crown_density": 0.88, "survival_rate": 0.98},
    {"species_id": "SP20", "species_name": "结缕草", "latin_name": "Zoysia japonica", "category": "草坪", "origin": "东亚", "flowering_season": "5-6月", "leaf_type": "草本", "water_requirement": "耐旱", "crown_density": 0.86, "survival_rate": 0.98},
    {"species_id": "SP21", "species_name": "月季", "latin_name": "Rosa chinensis", "category": "花卉", "origin": "中国", "flowering_season": "4-11月", "leaf_type": "落叶灌木", "water_requirement": "中等", "crown_density": 0.60, "survival_rate": 0.92},
    {"species_id": "SP22", "species_name": "紫薇", "latin_name": "Lagerstroemia indica", "category": "花卉", "origin": "中国华南", "flowering_season": "6-9月", "leaf_type": "落叶灌木", "water_requirement": "耐旱", "crown_density": 0.62, "survival_rate": 0.93},
    {"species_id": "SP23", "species_name": "葱兰", "latin_name": "Zephyranthes candida", "category": "花卉", "origin": "南美洲", "flowering_season": "7-9月", "leaf_type": "草本", "water_requirement": "中等", "crown_density": 0.63, "survival_rate": 0.93},
    {"species_id": "SP24", "species_name": "麦冬", "latin_name": "Ophiopogon japonicus", "category": "地被", "origin": "中国华东", "flowering_season": "5-8月", "leaf_type": "草本", "water_requirement": "喜湿", "crown_density": 0.74, "survival_rate": 0.96},
    {"species_id": "SP25", "species_name": "山茶", "latin_name": "Camellia japonica", "category": "灌木", "origin": "中国东部", "flowering_season": "1-3月", "leaf_type": "常绿阔叶", "water_requirement": "喜湿", "crown_density": 0.67, "survival_rate": 0.94},
    {"species_id": "SP26", "species_name": "紫叶李", "latin_name": "Prunus cerasifera", "category": "乔木", "origin": "亚洲西部", "flowering_season": "3-4月", "leaf_type": "落叶阔叶", "water_requirement": "中等", "crown_density": 0.71, "survival_rate": 0.94},
    {"species_id": "SP27", "species_name": "紫荆", "latin_name": "Cercis chinensis", "category": "灌木", "origin": "中国华中", "flowering_season": "3-4月", "leaf_type": "落叶阔叶", "water_requirement": "中等", "crown_density": 0.61, "survival_rate": 0.92},
    {"species_id": "SP28", "species_name": "石竹", "latin_name": "Dianthus chinensis", "category": "花卉", "origin": "中国北部", "flowering_season": "5-9月", "leaf_type": "草本", "water_requirement": "中等", "crown_density": 0.58, "survival_rate": 0.93},
    {"species_id": "SP29", "species_name": "鸢尾", "latin_name": "Iris tectorum", "category": "地被", "origin": "中国中部", "flowering_season": "4-5月", "leaf_type": "草本", "water_requirement": "喜湿", "crown_density": 0.72, "survival_rate": 0.96},
    {"species_id": "SP30", "species_name": "马尾松", "latin_name": "Pinus massoniana", "category": "乔木", "origin": "中国南方", "flowering_season": "4-5月", "leaf_type": "常绿针叶", "water_requirement": "耐旱", "crown_density": 0.69, "survival_rate": 0.94},
]

TYPE_CATEGORY = {
    "乔木林": ["乔木"],
    "灌木林": ["灌木"],
    "草坪": ["草坪"],
    "花卉地被": ["花卉", "地被"],
}

TYPE_COUNT = {
    "乔木林": (30, 70),
    "灌木林": (30, 60),
    "草坪": (1, 1),
    "花卉地被": (40, 90),
}

PLOT_TYPES = ["乔木林", "草坪", "花卉地被", "灌木林", "乔木林", "花卉地被"]

SOIL_TYPES = ["壤土", "砂壤土", "黏壤土", "砂质土"]
EXPOSURE = ["全日照", "半阴半阳", "疏林遮阴"]
IRRIGATION = ["滴灌", "喷灌", "人工浇灌", "自然降水"]

MAINT_STAFF = [s["staff_id"] for s in STAFF if s["post"] in ("园艺工", "绿化工", "花卉工")]
PATROL_STAFF = [s["staff_id"] for s in STAFF if s["post"] == "巡查员"]

WORK_TYPES = ["修剪", "浇灌", "施肥", "除草", "病虫害防治", "松土", "补植", "涂白"]
WORK_MATERIAL = {
    "修剪": ["修剪锯", "绿篱机"],
    "浇灌": ["喷淋水管"],
    "施肥": ["复合肥", "缓释肥", "有机肥"],
    "除草": ["除草剂", "人工拔除"],
    "病虫害防治": ["杀虫剂", "杀菌剂", "防护手套"],
    "松土": ["锄头"],
    "补植": ["苗木", "种植土"],
    "涂白": ["涂白剂", "毛刷"],
}
WORK_REMARK = {
    "修剪": ["剪除过密侧枝与下垂枝", "整形修剪，保持冠形完整", "枯枝落叶清理后修枝"],
    "浇灌": ["高温时段前补水浇灌", "沿种植带均匀浇灌", "久旱后集中浇灌一次"],
    "施肥": ["乔木穴施复合肥", "花灌木追肥促花", "地被层撒施缓释肥"],
    "除草": ["拔除行间杂草", "清除根系周边杂草", "沿线杂草人工清除"],
    "病虫害防治": ["喷施杀虫剂防治蚜虫", "防治叶斑病，摘除病叶", "巡查虫情后喷药防治"],
    "松土": ["树穴土壤疏松透气", "翻松板结土层"],
    "补植": ["补植缺失苗木", "更换长势衰弱植株"],
    "涂白": ["树干基部涂白防冻防虫", "统一涂白高度至1.2米"],
}
WEATHERS = ["晴", "多云", "阴", "小雨"]

ISSUES = [
    "西南角草坪发黄", "局部灌木有蚜虫迹象", "个别乔木枯枝未修剪",
    "地被层出现裸露斑秃", "排水沟边杂草较多", "部分苗木浇水不足",
    "座椅漆面局部脱落", "园路缝隙长出杂草", "指示标牌倾斜需扶正",
]

STATUS_POOL = ["正常"] * 7 + ["长势一般"] * 2 + ["缺水"] + ["病虫害"]

FACILITY_TYPES = ["景观亭", "廊架", "休闲座椅", "公共厕所", "健身器材", "花坛", "导览牌", "垃圾桶"]
FAC_CONDITION = ["完好", "完好", "完好", "一般", "破损"]
WATER_TYPES = ["景观湖", "池塘", "溪流"]
WATER_QUALITY = ["优", "良", "一般"]
TRAIL_SURFACE = ["透水砖", "青石板", "塑胶", "碎石", "沥青"]


def _random_date(start: date, end: date) -> str:
    delta = (end - start).days
    return (start + timedelta(days=rng.randint(0, delta))).isoformat()


# ------------------------- 各表生成器 -------------------------

def build_parks():
    rows = []
    for p in PARKS:
        rows.append({
            "park_id": p["park_id"],
            "name": p["name"],
            "district": p["district"],
            "address": p["address"],
            "level": p["level"],
            "area": p["area"],
            "build_date": p["build_date"],
            "open_hours": p["open_hours"],
            "ticket_price": p["ticket_price"],
            "phone": p["phone"],
            "manager_id": p["manager_id"],
            "green_ratio": p["green_ratio"],
            "geom": f"POINT({p['x']} {p['y']})",
        })
    return rows


def build_plots():
    rows = []
    idx = 1
    ox_opts = [-0.006, 0.0, 0.006]
    oy_opts = [-0.004, 0.004]
    for p in PARKS:
        for k, ptype in enumerate(PLOT_TYPES):
            ox = ox_opts[k % 3]
            oy = oy_opts[k // 3]
            cx, cy = p["x"] + ox, p["y"] + oy
            lo, hi = TYPE_COUNT[ptype]
            rows.append({
                "plot_id": f"G{idx:03d}",
                "park_id": p["park_id"],
                "plot_type": ptype,
                "area": rng.randint(1500, 3500),
                "plant_count": rng.randint(lo, hi),
                "soil_type": rng.choice(SOIL_TYPES),
                "exposure": rng.choice(EXPOSURE),
                "irrigation": rng.choice(IRRIGATION),
                "last_maintain_date": _random_date(date(2026, 3, 1), date(2026, 4, 15)),
                "geom": _poly_wkt(_rect_poly(cx, cy)),
            })
            idx += 1
    return rows


def build_records(plots):
    rows = []
    rid = 1
    species_by_cat = {}
    for sp in SPECIES:
        species_by_cat.setdefault(sp["category"], []).append(sp["species_id"])
    for plot in plots:
        cats = TYPE_CATEGORY[plot["plot_type"]]
        pool = [sid for c in cats for sid in species_by_cat.get(c, [])]
        k = 2 if rng.random() > 0.55 else 1
        chosen = rng.sample(pool, k=min(k, len(pool)))
        for sid in chosen:
            sp = next(s for s in SPECIES if s["species_id"] == sid)
            if sp["category"] == "草坪":
                qty, h, d = 1, 0.15, 0.0
            elif sp["category"] == "乔木":
                qty, h, d = rng.randint(10, 30), round(rng.uniform(3.0, 8.0), 1), round(rng.uniform(6.0, 18.0), 1)
            elif sp["category"] == "花卉":
                qty, h, d = rng.randint(40, 90), round(rng.uniform(0.3, 0.9), 1), 0.0
            else:
                qty, h, d = rng.randint(30, 60), round(rng.uniform(0.6, 1.6), 1), 0.0
            rows.append({
                "record_id": f"PR{rid:04d}",
                "plot_id": plot["plot_id"],
                "species_id": sid,
                "plant_date": _random_date(date(2019, 3, 1), date(2025, 5, 31)),
                "quantity": qty,
                "height_m": h,
                "diameter_cm": d,
                "source": rng.choice(["本地苗圃", "省内调拨", "外购苗木"]),
                "status": rng.choice(STATUS_POOL),
            })
            rid += 1
    return rows


def build_maintenance(plots):
    rows = []
    mid = 1
    for plot in plots:
        for n in range(2):
            wtype = rng.choice(WORK_TYPES)
            rows.append({
                "main_id": f"M{mid:03d}",
                "plot_id": plot["plot_id"],
                "staff_id": rng.choice(MAINT_STAFF),
                "m_date": _random_date(date(2026, 3, 5), date(2026, 4, 12)),
                "work_type": wtype,
                "cost": rng.randint(120, 500),
                "duration_h": round(rng.uniform(1.0, 4.0), 1),
                "material": rng.choice(WORK_MATERIAL[wtype]),
                "weather": rng.choice(WEATHERS),
                "remark": rng.choice(WORK_REMARK[wtype]),
            })
            mid += 1
    return rows


def build_inspections():
    rows = []
    iid = 1
    dates = ["2026-04-06", "2026-04-13", "2026-04-20"]
    for p in PARKS:
        for n in range(3):
            ok = rng.random() > 0.4
            rows.append({
                "insp_id": f"I{iid:03d}",
                "park_id": p["park_id"],
                "staff_id": rng.choice(PATROL_STAFF),
                "i_date": dates[n],
                "weather": rng.choice(WEATHERS),
                "patrol_route": f"正门—主园路—{p['name']}东区—返回",
                "result": "正常" if ok else "需关注",
                "score": rng.randint(85, 100) if ok else rng.randint(60, 84),
                "issue": "无" if ok else rng.choice(ISSUES),
            })
            iid += 1
    return rows


def build_water_bodies():
    rows = []
    wid = 1
    for p in PARKS:
        for k in range(2):
            cx, cy = p["x"] - 0.003 + k * 0.004, p["y"] + 0.003
            rows.append({
                "water_id": f"W{wid:03d}",
                "park_id": p["park_id"],
                "name": f"{p['name']}水体{k + 1}",
                "water_type": rng.choice(WATER_TYPES),
                "area": rng.randint(800, 3200),
                "depth_m": round(rng.uniform(0.8, 2.5), 1),
                "water_quality": rng.choice(WATER_QUALITY),
                "geom": _poly_wkt(_rect_poly(cx, cy, 0.0025, 0.0018)),
            })
            wid += 1
    return rows


def build_trails():
    rows = []
    tid = 1
    for p in PARKS:
        for k in range(2):
            yoff = 0.0 if k == 0 else 0.003
            x0, y0 = p["x"] - 0.005, p["y"] + yoff
            x1, y1 = p["x"] + 0.005, p["y"] + yoff + 0.002
            rows.append({
                "trail_id": f"T{tid:03d}",
                "park_id": p["park_id"],
                "name": f"{p['name']}步道{k + 1}",
                "length_m": rng.randint(300, 1200),
                "width_m": round(rng.uniform(1.5, 4.0), 1),
                "surface": rng.choice(TRAIL_SURFACE),
                "geom": _line_wkt([(x0, y0), (p["x"], p["y"] + yoff + 0.001), (x1, y1)]),
            })
            tid += 1
    return rows


def build_facilities():
    rows = []
    fid = 1
    for p in PARKS:
        for k in range(5):
            dx, dy = _jitter(p["x"], p["y"])
            ftype = FACILITY_TYPES[(fid + k) % len(FACILITY_TYPES)]
            rows.append({
                "fac_id": f"F{fid:03d}",
                "park_id": p["park_id"],
                "fac_type": ftype,
                "name": f"{p['name']}{ftype}{k + 1}号",
                "install_date": _random_date(date(2010, 1, 1), date(2024, 12, 31)),
                "condition": rng.choice(FAC_CONDITION),
                "geom": f"POINT({dx} {dy})",
            })
            fid += 1
    return rows


# ------------------------- 建表与初始化 -------------------------

def init_park_db(reset: bool = True) -> Database:
    if reset and os.path.exists(DATA_DIR):
        shutil.rmtree(DATA_DIR)

    db = Database(DATA_DIR, sort_type="quick", locate_type="binary")

    # 1. park（点，空间）
    db.create_table(
        "park", primary_key="park_id", geom_col="geom",
        columns=["park_id", "name", "district", "address", "level", "area", "build_date",
                 "open_hours", "ticket_price", "phone", "manager_id", "green_ratio", "geom"],
    )
    db.insert_many("park", build_parks())

    # 2. green_plot（面，空间）
    db.create_table(
        "green_plot", primary_key="plot_id", geom_col="geom",
        columns=["plot_id", "park_id", "plot_type", "area", "plant_count", "soil_type",
                 "exposure", "irrigation", "last_maintain_date", "geom"],
    )
    plots = build_plots()
    db.insert_many("green_plot", plots)

    # 3. species
    db.create_table(
        "species", primary_key="species_id",
        columns=["species_id", "species_name", "latin_name", "category", "origin",
                 "flowering_season", "leaf_type", "water_requirement", "crown_density", "survival_rate"],
    )
    db.insert_many("species", SPECIES)

    # 4. plant_record（M:N）
    db.create_table(
        "plant_record", primary_key="record_id",
        columns=["record_id", "plot_id", "species_id", "plant_date", "quantity",
                 "height_m", "diameter_cm", "source", "status"],
    )
    db.insert_many("plant_record", build_records(plots))

    # 5. staff
    db.create_table(
        "staff", primary_key="staff_id",
        columns=["staff_id", "name", "gender", "age", "phone", "post", "team", "hire_date", "salary", "cert"],
    )
    db.insert_many("staff", STAFF)

    # 6. maintenance
    db.create_table(
        "maintenance", primary_key="main_id",
        columns=["main_id", "plot_id", "staff_id", "m_date", "work_type", "cost",
                 "duration_h", "material", "weather", "remark"],
    )
    db.insert_many("maintenance", build_maintenance(plots))

    # 7. inspection
    db.create_table(
        "inspection", primary_key="insp_id",
        columns=["insp_id", "park_id", "staff_id", "i_date", "weather", "patrol_route",
                 "result", "score", "issue"],
    )
    db.insert_many("inspection", build_inspections())

    # 8. water_body（面，空间）
    db.create_table(
        "water_body", primary_key="water_id", geom_col="geom",
        columns=["water_id", "park_id", "name", "water_type", "area", "depth_m", "water_quality", "geom"],
    )
    db.insert_many("water_body", build_water_bodies())

    # 9. trail（线，空间）
    db.create_table(
        "trail", primary_key="trail_id", geom_col="geom",
        columns=["trail_id", "park_id", "name", "length_m", "width_m", "surface", "geom"],
    )
    db.insert_many("trail", build_trails())

    # 10. facility（点，空间）
    db.create_table(
        "facility", primary_key="fac_id", geom_col="geom",
        columns=["fac_id", "park_id", "fac_type", "name", "install_date", "condition", "geom"],
    )
    db.insert_many("facility", build_facilities())

    # 视图：乔木林视图
    db.create_view(
        view_name="arbor_view", base_table="green_plot",
        columns=["plot_id", "park_id", "plot_type", "area", "plant_count"],
        filter_rule={"col": "plot_type", "op": "==", "value": "乔木林"},
    )
    # 视图：完好设施视图
    db.create_view(
        view_name="intact_facility_view", base_table="facility",
        columns=["fac_id", "park_id", "fac_type", "name", "condition"],
        filter_rule={"col": "condition", "op": "==", "value": "完好"},
    )

    return db


def render_park_map(db: Database, save_path: str) -> bool:
    """绘制公园、绿地、水体、园路、设施五类空间要素分布图"""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from minidb.spatial import Geometry
    except ImportError:
        print("⚠️ 未安装 matplotlib，无法绘图")
        return False

    plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    type_colors = {"乔木林": "#15803d", "草坪": "#86efac", "花卉地被": "#f472b6", "灌木林": "#4ade80"}

    fig, ax = plt.subplots(figsize=(12, 8))
    seen = set()
    all_x, all_y = [], []

    # 水体（面，蓝色）
    for w in db.select_all("water_body"):
        g = Geometry.from_wkt(w["geom"])
        xs = [p[0] for p in g.coords]; ys = [p[1] for p in g.coords]
        ax.fill(xs, ys, alpha=0.30, color="#38bdf8", edgecolor="#0369a1", linewidth=0.9,
                label="景观水体" if "景观水体" not in seen else "")
        seen.add("景观水体"); all_x.extend(xs); all_y.extend(ys)

    # 园路（线，棕色）
    for t in db.select_all("trail"):
        g = Geometry.from_wkt(t["geom"])
        xs = [p[0] for p in g.coords]; ys = [p[1] for p in g.coords]
        ax.plot(xs, ys, color="#a16207", lw=1.4, alpha=0.8,
                label="园路步道" if "园路步道" not in seen else "")
        seen.add("园路步道"); all_x.extend(xs); all_y.extend(ys)

    # 绿地（面）
    for gp in db.select_all("green_plot"):
        g = Geometry.from_wkt(gp["geom"])
        xs = [p[0] for p in g.coords]; ys = [p[1] for p in g.coords]
        pt = gp["plot_type"]
        ax.fill(xs, ys, alpha=0.45, color=type_colors.get(pt, "#22c55e"),
                edgecolor="#14532d", linewidth=0.9, label=pt if pt not in seen else "")
        seen.add(pt); all_x.extend(xs); all_y.extend(ys)

    # 设施（点，紫色方块）
    for f in db.select_all("facility"):
        g = Geometry.from_wkt(f["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], marker="s", s=28, color="#7c3aed", zorder=5,
                   label="园林设施" if "园林设施" not in seen else "")
        seen.add("园林设施"); all_x.append(x); all_y.append(y)

    # 公园中心（红星）
    for idx, p in enumerate(db.select_all("park")):
        g = Geometry.from_wkt(p["geom"])
        x, y = g.coords[0]
        ax.scatter([x], [y], c="#dc2626", marker="*", s=160, zorder=6,
                   label="公园中心" if idx == 0 else "")
        ax.annotate(p["name"], (x, y), textcoords="offset points", xytext=(8, 6),
                    fontsize=8, color="#991b1b")
        all_x.append(x); all_y.append(y)

    ax.set_xlim(min(all_x) - 0.006, max(all_x) + 0.020)
    ax.set_ylim(min(all_y) - 0.006, max(all_y) + 0.006)
    ax.set_title("公园绿地空间要素分布图 (MiniDB)")
    ax.set_xlabel("经度 (Longitude)")
    ax.set_ylabel("纬度 (Latitude)")
    ax.grid(True, linestyle="--", alpha=0.35)
    ax.legend(loc="upper right", fontsize=9, ncol=2)

    plt.savefig(save_path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    print(f"[GIS] 公园绿地地图已保存至：{save_path}")
    return True


if __name__ == "__main__":
    db = init_park_db(reset=True)
    print("✅ 公园绿地 MiniDB 初始化完成！共 %d 张表：" % len(db.tables))
    for tname in db.tables:
        print(f"  - {tname:<16} 记录数: {len(db.select_all(tname))}")
    render_park_map(db, os.path.join(DATA_DIR, "park_map.png"))
