"""말 걸기의 대본 (#83). 이 파일을 고치고 돌리면 게임이 읽는 표(data/talk.json)와
사람이 읽는 대본(game/design/talk-script.md)을 함께 만든다. 대사는 Claude가 썼고 사용자가 고친다.

쓰는 법: python3 game/godot/tools/make_talk.py

대화: talk(이름, 상대, 고른 일, 줄들, 조건, 대답들)
줄: (말하는 사람, 자막, 말투, 영어 대사, 영어로 적은 말투의 지시). 나=주인공, 그=상대
자막은 한국어이고 음성은 영어다 (사용자가 정함).
줄의 번호(<이름>-1, 대답은 <이름>-a1, <이름>-b1)는 소리 파일의 이름이 된다. 소리를 만든 뒤에는 이름을 바꾸지 않는다.
"""
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
TALKS = []
나, 그 = "hero", "you"


def talk(name, who, act, lines, when=None, ask=None):
    def rows(part, tag):
        out = []
        for i, (by, text, tone, en, style) in enumerate(part):
            l = {"id": f"{who}-{act}-{name}-{tag}{i + 1}", "by": who if by == 그 else by, "text": text, "tone": tone, "en": en, "style": style}
            out.append(l)
        return out
    t = {"id": f"{who}-{act}-{name}", "who": who, "act": act}
    if when: t["when"] = when
    t["lines"] = rows(lines, "")
    if ask: t["ask"] = [{"text": b, "lines": rows(part, "ab"[k])} for k, (b, part) in enumerate(ask)]
    TALKS.append(t)


DAY = ["morning", "noon", "late"]
WARM = ["spring", "summer", "autumn"]

# ---- 농부의 아내: 편하고 다정하다. 주인공은 "~소, ~하오"로 짧게 답한다 ----
talk("home", "wife", "greet", [(나, "나 왔소.", "짧고 편하게", "I'm home.", "quiet, worn out, relieved"), (그, "왔어요? 손이 다 텄네요. 이리 줘 봐요.", "반갑다가 걱정스럽게", "You're back? Oh, your hands are all cracked. Here, let me see.", "glad, then gently concerned")])
talk("sheep", "wife", "greet", [(나, "별일 없었소?", "무심한 듯 다정하게", "Anything happen while I was out?", "offhand, but he cares"), (그, "양 한 마리가 울타리를 넘은 것 말고는요.", "웃음을 참으며", "Nothing. Well... except one sheep got over the fence.", "holding back a laugh")])
talk("hungry", "wife", "greet", [(나, "바쁘오?", "슬쩍 떠보듯", "Busy?", "testing the water, half a smile"), (그, "당신 얼굴 볼 틈은 있어요.", "장난스럽게", "Never too busy to look at you.", "playful, teasing")])
talk("morning", "wife", "greet", [(나, "일찍 일어났구려.", "잠이 덜 깬 목소리로", "You're up early.", "voice still thick with sleep"), (그, "햇살이 먼저 깨우던걸요. 죽 먹고 나가요.", "산뜻하게", "The sun woke me first. Have some porridge before you go.", "bright and fresh")], {"time": ["morning"]})
talk("evening", "wife", "greet", [(나, "오늘 일은 끝났소.", "지쳤지만 후련하게", "That's the work done for today.", "tired but satisfied"), (그, "고생했어요. 이제 불 옆에 앉아 쉬어요.", "포근하게", "You've worked hard. Come, sit by the fire.", "warm and comforting")], {"time": ["evening"]})
talk("night", "wife", "greet", [(나, "아직 안 잤소?", "낮은 목소리로", "Still awake?", "low, soft"), (그, "불씨만 덮어 두고 자려고요.", "졸린 듯 조용히", "I'll just cover the embers, then I'm off to bed.", "sleepy and quiet")], {"time": ["night"]})
talk("snow", "wife", "greet", [(나, "눈이 무릎까지 오겠소.", "발을 털며", "It'll be knee-deep by morning.", "stamping off the snow"), (그, "문부터 닫아요. 바람 들어와요.", "다급하지만 다정하게", "Shut the door first! You're letting the wind in.", "urgent but affectionate")], {"season": ["winter"], "in": True})

talk("barley", "wife", "chat", [
    (그, "보리가 제법 여물었어요. 아침에 한 줌 비벼 봤어요.", "들떠서", "The barley's nearly ripe. I rubbed a handful this morning.", "excited"),
    (나, "올해는 겨울이 덜 무섭겠군.", "안심하며 느긋하게", "Winter won't bite so hard this year.", "easing, low, half to himself"),
    (그, "비가 오기 전에 베어야 할 텐데. 언제 시작할까요?", "조금 걱정하며", "We should cut it before the rain comes. When shall we start?", "a little worried")],
    {"season": ["summer"], "in": False}, [
    ("내일 합시다", [(나, "내일 해 뜨면 바로 합시다.", "단단하게", "Tomorrow. First light.", "firm"), (그, "그럼 오늘 밤에 낫을 갈아 둘게요.", "기운차게", "Then I'll sharpen the sickles tonight.", "eager and lively")]),
    ("더 두고 봅시다", [(나, "며칠만 더 두고 봅시다. 비는 아직 멀었소.", "하늘을 살피듯", "Give it a few more days. No rain coming yet.", "studying the sky"), (그, "당신 하늘 보는 눈은 믿으니까요.", "장난스럽게", "Well, I do trust your eye for the sky.", "playful")])])
talk("wind", "wife", "chat", [
    (그, "오늘은 바람이 순하네요. 물도 잔잔하겠어요.", "귀를 기울이듯 천천히", "The wind is low today. The water must be calm.", "slowly, as if listening"),
    (나, "배를 띄우기 좋은 날이오.", "느긋하게", "Good day to take the boat out.", "easy, unhurried"),
    (그, "나갈 거예요?", "아무렇지 않은 척", "Are you going out?", "pretending not to mind")],
    {"time": DAY, "season": WARM, "in": False}, [
    ("다녀오겠소", [(나, "해 지기 전에 돌아오겠소.", "다짐하듯", "I'll be back before sundown.", "a plain promise"), (그, "멀리는 가지 말아요. 국 식어요.", "다정하게 나무라듯", "Don't go too far. The soup will get cold.", "fondly scolding")]),
    ("오늘은 쉬겠소", [(나, "오늘은 당신 곁에 있겠소.", "조금 쑥스럽게", "Today, I'm staying with you.", "a little awkward, tender"), (그, "그럼 장작이나 패 줘요.", "웃으며", "Then you can chop some firewood.", "smiling")])])
talk("wool", "wife", "chat", [
    (그, "양털을 다 자았어요. 당신 윗도리 하나는 나오겠어요.", "뿌듯하게", "I've spun all the wool. There's enough for a new tunic for you.", "proud"),
    (나, "지금 것도 아직 입을 만하오.", "대수롭지 않게", "This one's still got some wear in it.", "shrugging it off"),
    (그, "팔꿈치가 다 해졌잖아요. 무슨 색이 좋아요?", "다정하게 타박하듯", "The elbows are worn right through! What colour would you like?", "fondly scolding")], None, [
    ("푸른색", [(나, "푸른색이 좋겠소. 지금처럼.", "잠시 생각하고", "Blue. Same as this one.", "after a moment's thought"), (그, "대청풀이 남았나 봐야겠네요.", "셈하듯", "I'll have to see if there's any woad left.", "thinking it over")]),
    ("붉은색", [(나, "붉은색으로 합시다. 당신 옷처럼.", "슬쩍 웃으며", "Red. Like yours.", "a small smile"), (그, "둘이 나란히 서면 볼 만하겠어요.", "웃음을 터뜨리며", "We'd make quite a sight, side by side.", "breaking into a laugh")])])
talk("guest", "wife", "chat", [
    (그, "손님이 계시니 집이 환해졌어요. 불편하시진 않을까요?", "목소리를 조금 낮춰서", "The house feels brighter with a guest. Do you think she's comfortable?", "voice slightly lowered, confiding"),
    (나, "편해 보이셨소.", "담담하게", "She seems comfortable enough.", "matter-of-fact"),
    (그, "그럼 내일은 아껴 둔 버터를 꺼낼래요.", "신이 나서", "Then tomorrow I'll bring out the good butter.", "delighted")])
talk("sleep", "wife", "chat", [
    (그, "불을 보고 있으면 아무 생각이 안 나요.", "나른하게", "When I watch the fire, my mind goes quiet.", "drowsy and dreamy"),
    (나, "그래서 좋은 거요.", "나직하게", "That's the good of it.", "low, content"),
    (그, "조금만 더 보다가 잘까요?", "속삭이듯", "Shall we watch it a little longer?", "almost whispering")],
    {"time": ["night"], "in": True}, [
    ("그럽시다", [(나, "그럽시다. 장작 하나만 더 넣고.", "편안하게", "Let's. One more log first.", "at ease"), (그, "그럼 어깨 좀 빌려줘요.", "졸린 듯", "Lend me your shoulder, then.", "sleepy and tender")]),
    ("먼저 주무시오", [(나, "먼저 주무시오. 불은 내가 보겠소.", "부드럽게", "You go on to bed. I'll mind the fire.", "gentle"), (그, "너무 늦게까지 있지 말아요.", "하품을 참으며", "Don't stay up too late.", "stifling a yawn")])])
talk("winter", "wife", "chat", [
    (그, "광에 말린 생선이 아직 넉넉해요.", "안심시키듯", "There's still plenty of dried fish in the storehouse.", "reassuring"),
    (나, "봄까지 버티겠소?", "조심스럽게", "Will it last till spring?", "careful, a little worried"),
    (그, "아껴 먹으면요. 당신이 몰래 집어 먹지만 않으면.", "눈을 흘기듯", "If we're careful. And if you stop sneaking bites.", "mock glare, teasing")], {"season": ["winter"]})
talk("spring", "wife", "chat", [
    (그, "눈 녹은 자리에 풀이 올라왔어요. 봤어요?", "들떠서", "There's grass coming up where the snow melted. Did you see?", "excited"),
    (나, "양들이 먼저 알더군.", "빙긋이", "The sheep knew before we did.", "dry, amused"),
    (그, "올해는 파를 더 심을까요, 순무를 더 심을까요?", "즐겁게 고민하며", "Shall we plant more leeks this year, or more turnips?", "happily undecided")],
    {"season": ["spring"], "in": False}, [
    ("파가 좋소", [(나, "파가 좋소. 국에는 파만 한 게 없소.", "입맛을 다시듯", "Leeks. Nothing better in a soup.", "already tasting it"), (그, "그 말 할 줄 알았어요.", "웃으며", "I knew you'd say that.", "laughing softly")]),
    ("순무로 합시다", [(나, "순무로 합시다. 겨울에 든든하오.", "진지하게", "Turnips. They'll see us through winter.", "serious"), (그, "당신도 이제 살림꾼이 다 됐네요.", "놀리듯", "Listen to you. Quite the householder now.", "teasing")])])
talk("autumn", "wife", "chat", [
    (그, "보릿단이 서 있는 걸 보면 배가 불러요.", "흐뭇하게", "Just seeing those sheaves standing there makes me feel full.", "contented"),
    (나, "당신이 반은 베었소.", "고마움을 담아 짧게", "You cut half of them yourself.", "brief, grateful"),
    (그, "반은 무슨. 셋에 둘은 내가 했어요.", "으스대듯", "Half? More like two out of three.", "playfully boastful")], {"season": ["autumn"], "in": False})

# ---- 영주의 아내: 손님이다. 젊고 발랄하지만 품위가 있다 (사용자가 정함). 주인공은 "~습니다"로 높인다 ----
talk("quiet", "lady", "greet", [(나, "편히 지내고 계십니까, 부인.", "예를 갖춰 짧게", "I hope you're comfortable here, my lady.", "courteous, brief"), (그, "그대의 집은 조용해서 좋군요.", "산뜻하게, 진심으로", "Your home is so quiet. I like that.", "bright and sincere")])
talk("wants", "lady", "greet", [(나, "필요한 것이 있으면 말씀하십시오.", "공손하게", "If you need anything, just say so.", "courteous"), (그, "그럼 잠시 말동무가 되어 주세요.", "반갑게, 살짝 조르듯", "Then keep me company for a while.", "glad, with a playful hint of pleading")])
talk("rest", "lady", "greet", [(나, "불편한 것은 없으십니까.", "공손하게", "Any troubles, my lady?", "courteous"), (그, "없어요. 떠나기 싫어질까 봐 걱정인걸요.", "웃으며 가볍게", "None at all. My only worry is that I won't want to leave.", "light, smiling")])
talk("morning", "lady", "greet", [(나, "잘 주무셨습니까, 부인.", "예를 갖춰 짧게", "Did you sleep well, my lady?", "courteous, brief"), (그, "물소리에 깼어요. 참 좋던걸요.", "맑고 상쾌하게", "The sound of the water woke me. It was rather lovely.", "fresh and sunny")], {"time": ["morning"]})
talk("night", "lady", "greet", [(나, "밤이 깊었습니다, 부인.", "낮은 목소리로", "It's late, my lady.", "low, quiet"), (그, "알아요. 불 꺼지는 것만 보고 잘게요.", "목소리를 낮춰 장난스럽게", "I know. I only want to watch the fire go out.", "hushed but playful")], {"time": ["night"]})
talk("snow", "lady", "greet", [(나, "날이 찹니다. 겉옷을 내어 드릴까요.", "걱정하며 공손하게", "It's cold out. Shall I fetch you a cloak?", "concerned, courteous"), (그, "괜찮아요. 찬 공기도 반가운걸요.", "상쾌하게 숨을 들이마시듯", "No, thank you. Even the cold air is welcome.", "invigorated, breathing it in")], {"season": ["winter"], "in": False})

talk("fjord", "lady", "chat", [
    (그, "내 남편의 집에서는 물이 보이지 않아요. 여기는 어디서나 보이는군요.", "감탄하며", "You can't see the water from my husband's hall. Here, it's everywhere.", "full of wonder"),
    (나, "매일 보니 좋은 줄도 모르고 살았습니다.", "멋쩍게", "I see it every day. I suppose I'd stopped noticing.", "a little sheepish"),
    (그, "그대는 저 물 너머로 가 본 적이 있나요?", "눈을 반짝이며", "Have you ever sailed beyond that water?", "eager and curious")], {"in": False}, [
    ("있습니다", [(나, "한 번 있습니다. 돌아오는 길이 더 길었습니다.", "담담하게", "Once. The way home was longer.", "flat, holding something back"), (그, "돌아올 곳이 있었으니 그랬겠지요.", "다정하게 헤아리며", "Perhaps because you had a home to come back to.", "warm, understanding")]),
    ("아직입니다", [(나, "아직입니다. 언젠가는 가겠지요.", "솔직하게", "Not yet. Someday, maybe.", "honest"), (그, "서두르지 말아요. 바다는 기다려 줄 거예요.", "북돋우듯 밝게", "Don't rush. The sea will wait for you.", "bright and encouraging")])])
talk("bread", "lady", "chat", [
    (그, "그대 아내의 빵이 맛있더군요. 굽는 법을 물어봐야겠어요.", "즐거워하며", "Your wife's bread is wonderful. I must ask her how she bakes it.", "pleased"),
    (나, "들으면 기뻐할 겁니다.", "흐뭇하게", "She'll be glad to hear it.", "quietly pleased"),
    (그, "비밀이라고 하면 어쩌지요?", "장난스럽게, 그러나 점잖게", "And if she says it's a secret?", "playful yet dignified")], None, [
    ("돕겠습니다", [(나, "그때는 제가 돕겠습니다.", "웃음을 머금고", "Then I'll put in a word for you.", "a smile held back"), (그, "든든한 제 편이 생겼네요.", "즐거워하며", "Then I have a strong ally.", "amused")]),
    ("저도 모릅니다", [(나, "저한테도 안 알려 줍니다.", "진지한 척", "She's never told me, either.", "mock serious"), (그, "그럼 정말 귀한 비밀인가 봐요.", "작게 웃으며", "Then it must be a precious secret indeed.", "with a small laugh")])])
talk("hall", "lady", "chat", [
    (그, "큰 집에는 말이 많아요. 벽에도 귀가 있지요.", "씁쓸하게, 가볍게", "In a great hall, people talk. Even the walls have ears.", "wry, light"),
    (나, "여기 벽에는 바람만 듭니다.", "무뚝뚝하게", "The only thing in these walls is the wind.", "gruff, dry"),
    (그, "그래서 숨이 쉬어지나 봐요.", "안도하듯", "Perhaps that's why I can breathe here.", "relieved")])
talk("field", "lady", "chat", [
    (그, "이 밭을 모두 그대가 일구었나요?", "감탄하며", "Did you clear all of this land yourself?", "admiring"),
    (나, "아버지가 일구신 밭입니다. 저는 이어받았을 뿐입니다.", "겸손하게", "My father cleared it. I just keep it going.", "humble"),
    (그, "이어 가는 일이 더 어려운 법이에요.", "진심을 담아", "Carrying it on is often the harder part.", "sincere")], {"time": DAY, "in": False})
talk("winter", "lady", "chat", [
    (그, "눈이 오면 소리가 다 묻히는군요.", "신기해하며 소곤소곤", "When it snows, every sound disappears.", "hushed with wonder"),
    (나, "길이 열리려면 한참 남았습니다.", "조심스럽게", "It'll be a good while before the roads open.", "careful"),
    (그, "그럼 조금 더 신세를 져도 될까요?", "미안한 듯 웃으며", "Then may I trouble you a little longer?", "apologetic smile")], {"season": ["winter"]}, [
    ("얼마든지요", [(나, "얼마든지 머무십시오.", "선뜻", "Stay as long as you like.", "without hesitation"), (그, "그 말을 기다렸어요.", "환하게, 그러나 조용히", "I was hoping you'd say that.", "quietly radiant")]),
    ("좋다마다요", [(나, "아내가 더 좋아할 겁니다.", "웃음을 머금고", "My wife would be happier than anyone.", "a smile held back"), (그, "그럼 밥값은 이야기로 치를게요.", "장난스럽게", "Then I'll pay for my bread with stories.", "playful")])])
talk("fire", "lady", "chat", [
    (그, "불가에 앉으면 다들 옛이야기를 하지요.", "불을 바라보듯", "Sit people by a fire, and out come the old tales.", "gazing at the fire"),
    (나, "저는 이야기 재주가 없습니다.", "멋쩍게", "I'm no storyteller.", "sheepish"),
    (그, "듣는 재주도 재주예요.", "다정하게", "Listening is a gift, too.", "kind")], {"time": ["night"], "in": True})

NAME = {"wife": "아내", "lady": "영주의 아내", "hero": "나"}
ACT = {"greet": "인사하기", "chat": "이야기하기"}
WORD = {"morning": "아침", "noon": "낮", "late": "늦은 오후", "evening": "저녁", "night": "밤",
        "spring": "봄", "summer": "늦여름", "autumn": "가을", "winter": "겨울"}


def when_text(w):
    out = [", ".join(WORD[x] for x in w[k]) for k in ("season", "time") if k in w]
    if "in" in w: out.append("집 안" if w["in"] else "바깥")
    return " · ".join(out) or "언제나"


def script():
    out = ["# 말 걸기의 대본", "",
           "이 문서는 `game/godot/tools/make_talk.py`가 만든다. 고칠 때에는 그 파일을 고치고 다시 돌린다. "
           "대사는 모두 Claude가 쓴 것이고, 사용자가 읽고 고친다 (#83). 괄호 안은 말투다. 자막은 한국어로 나오고, 밑에 적은 영어가 음성이다.", ""]
    for who in ("wife", "lady"):
        for act in ("greet", "chat"):
            out += [f"## {NAME[who]}: {ACT[act]}", ""]
            for t in TALKS:
                if (t["who"], t["act"]) != (who, act): continue
                out += [f"### {t['id'].split('-', 2)[2]} ({when_text(t.get('when', {}))})", ""]
                row = lambda l, pad="": f"{pad}- **{NAME[l['by']]}:** {l['text']} _({l['tone']})_" + f"<br>{l['en']}"
                out += [row(l) for l in t["lines"]]
                for a in t.get("ask", []):
                    out += [f"- 대답 **[{a['text']}]**"] + [row(l, "  ") for l in a["lines"]]
                out.append("")
    return "\n".join(out)


rows = ",\n".join("  " + json.dumps(t, ensure_ascii=False) for t in TALKS)
note = "말 걸기의 대사 (#83). tools/make_talk.py가 만든다. 형식은 scripts/talk_lines.gd에 있다."
(HERE.parent / "data").mkdir(exist_ok=True)
(HERE.parent / "data/talk.json").write_text('{\n "note": %s,\n "talks": [\n%s\n ]\n}\n' % (json.dumps(note, ensure_ascii=False), rows))
(HERE.parents[1] / "design/talk-script.md").write_text(script())
lines = [l for t in TALKS for l in t["lines"] + [x for a in t.get("ask", []) for x in a["lines"]]]
print(f"대화 {len(TALKS)}개, 줄 {len(lines)}개, 글자 {sum(len(l['text'].replace(' ', '')) for l in lines)}개")
