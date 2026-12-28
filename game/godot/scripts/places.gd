class_name Places
extends RefCounted
# 확대 지도에서 눌러 갈 수 있는 곳의 목록 (#93). 대도시를 만들면 여기에 그 맵의 함수를 더한다. (Claude가 정한 결정)
# icon은 pipeline/ui/map_art.py의 ICONS에 있는 이름이다

# 농장. go는 갈 자리(없으면 at에서 걸을 수 있는 가장 가까운 곳), at은 표시를 찍을 자리다
static func farm(main) -> Array:
	var w: World = main.world
	var f: Dictionary = w.farm.info
	var l := [{"name": "집", "farm": true, "icon": "house", "at": Vector2(w.terrain.house.pos[0], w.terrain.house.pos[2]), "go": w.from_house(-4.2, 4.4)}]
	l.append({"name": "선착장", "icon": "jetty", "at": Vector2(7.0, 38.0), "go": main.ride.stand, "look": Vector2(main.ride.home.origin.x, main.ride.home.origin.z)})
	for p in w.people.list: l.append({"name": Talk.NAME.get(p.who, "사람"), "icon": "person", "follow": p})
	var b: Dictionary = w.terrain.bridge
	l.append({"name": "다리", "icon": "bridge", "at": (Vector2(b.a[0], b.a[1]) + Vector2(b.b[0], b.b[1])) * 0.5})
	var put := func(title: String, group: String, id: String, icon: String) -> void:
		for q in f.get(group, []):
			if q.name == id: l.append({"name": title, "icon": icon, "at": Vector2(q.x, q.z)})
	put.call("창고", "yard", "storehouse", "store")
	put.call("우물", "yard", "well", "well")
	put.call("훈제막", "beach", "smokehouse", "smoke")
	put.call("수련장", "training", "pell", "sword")
	for q in f.get("plots", []): l.append({"name": "텃밭" if q.name == "garden" else "돼지우리", "icon": "leaf" if q.name == "garden" else "pig", "at": Vector2(q.rect[0] + q.rect[2], q.rect[1] + q.rect[3]) * 0.5})
	put.call("덕장", "beach", "rack1", "rack")
	for kind in [["barley", "보리밭"], ["oats", "귀리밭"]]:
		for q in f.get("fields", []):
			if q.kind != kind[0]: continue
			var c := Vector2.ZERO
			for v in q.poly: c += Vector2(v[0], v[1]) / q.poly.size()
			l.append({"name": kind[1], "icon": "grain", "at": c})
			break
	for q in f.get("gates", []): if q.name == "pasture": l.append({"name": "방목지", "icon": "sheep", "at": Vector2(q.center[0], q.center[1] - 6.0)})
	if not f.get("haystacks", []).is_empty(): l.append({"name": "건초더미", "icon": "hay", "at": Vector2(f.haystacks[1].x, f.haystacks[1].z)})
	return l

# 원해: 찾은 고기 떼
static func sea(main) -> Array:
	var l := []
	var f: Flock = main.sea.flock
	for i in f.sites.size():
		if f.found[i]: l.append({"name": "고기 떼", "icon": "fish", "at": Vector2(f.sites[i][0], f.sites[i][1])})
	return l
