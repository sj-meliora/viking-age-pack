class_name Places
extends RefCounted
# 확대 지도에서 눌러 갈 수 있는 곳의 목록 (#93). 대도시를 만들면 여기에 그 맵의 함수를 더한다. (Claude가 정한 결정)
# icon은 pipeline/ui/map_art.py의 ICONS에 있는 이름이다

# 농장. 창고, 우물, 훈제막, 다리, 건초더미는 사용자가 필요 없다고 해서 뺐다. go는 갈 자리(없으면 at에서 걸을 수 있는 가장 가까운 곳), at은 표시를 찍을 자리다
static func farm(main) -> Array:
	var w: World = main.world
	var f: Dictionary = w.farm.info
	var l := [{"name": "집", "farm": true, "icon": "house", "at": Vector2(w.terrain.house.pos[0], w.terrain.house.pos[2]), "go": w.from_house(-4.2, 4.4)}]
	# 선착장은 다른 맵으로 나가는 붉은 도장이 맡는다 (map_sheet.gd)
	for p in w.people.list: l.append({"name": Talk.NAME.get(p.who, "사람"), "icon": p.who, "follow": p})
	var put := func(title: String, group: String, id: String, icon: String) -> void:
		for q in f.get(group, []):
			if q.name == id: l.append({"name": title, "icon": icon, "at": Vector2(q.x, q.z)})
	put.call("수련장", "training", "pell", "sword")
	for q in f.get("plots", []): l.append({"name": "텃밭" if q.name == "garden" else "돼지우리", "icon": "leaf" if q.name == "garden" else "pig", "at": Vector2(q.rect[0] + q.rect[2], q.rect[1] + q.rect[3]) * 0.5})
	put.call("덕장", "beach", "rack1", "rack")
	var crop: Array = f.get("fields", []) # 보리와 귀리를 나누지 않는다. 표시는 다리에서 가까운 첫 밭에 둔다
	if not crop.is_empty():
		var c := Vector2.ZERO
		for v in crop[0].poly: c += Vector2(v[0], v[1]) / crop[0].poly.size()
		l.append({"name": "곡식밭", "icon": "grain", "at": c})
	for q in f.get("gates", []): if q.name == "pasture": l.append({"name": "방목지", "icon": "sheep", "at": Vector2(q.center[0], q.center[1] - 6.0)})
	return l

# 원해: 어장. 새 떼의 자리이고, 찾기 전에도 보인다 (사용자가 정함, 2026-12-29)
static func sea(main) -> Array:
	var l := []
	var f: Flock = main.sea.flock
	for i in f.sites.size():
		l.append({"name": "어장", "icon": "fish", "at": Vector2(f.sites[i][0], f.sites[i][1])})
	return l
