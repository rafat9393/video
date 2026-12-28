---
name: filmcraft-assembly
description: Join the approved chapters in FilmCraft with music and sounds, export the video, and write its publishing package. Stage 05.
---

# التجميع في FilmCraft

## 1. الموسيقى والمؤثرات

- يختار المنفذ الموسيقى والمؤثرات ويأتي بها: موسيقى في `edit/music/`، ومؤثر في `edit/sfx/` لكل سطر `sound` في سكربتات المشاهد، بالاسم الذي يعطيه له الفتح. الاسم هو المكان: مؤثر ذروته بعد بدايته يُسمّى أبكر بقدرها.
- **الموسيقى تتبع القصة**: قطعتان إلى أربع من جو واحد لعشر دقائق، تتبدل عند حدود الفصول حيث يتبدل المعنى، وتخلو لحظة قبل أقوى جملة. وتحتها هواء المكان إن احتاجه.
- **المستويات**: صوت رافت أعلى ما في الفيديو، والموسيقى تحته وترتفع بين الجمل، والمؤثرات فوق الموسيقى ولا تغطي كلمة. والعلوّ النهائي (−14 LUFS) يضبطه التصدير.

## 2. الوصفات

`edit/film.jsonl`، والبداية بـ`"frame"` أو `"seconds"`، والمدة كائن منهما: `{"frame": 203}`، لأن الرقم وحده لا يُقرأ إطارًا ولا ثانية.

```json
{"id": "file.import", "params": {"paths": ["edit/music/opening.wav", "edit/music/rise.wav"]}, "as": ["opening", "rise"]}
{"id": "timeline.place", "params": {"item": "@opening", "track": "A2", "frame": 0, "duration": {"frame": <إلى أين>}}, "as": "music-1"}
{"id": "timeline.place", "params": {"item": "@rise", "track": "A2", "frame": <بداية الفصل>, "duration": {"frame": <إلى أين>}}, "as": "music-2"}
{"id": "clip.audioGain", "params": {"clips": ["@music-1", "@music-2"], "mode": "set", "db": -12}}
{"id": "sequence.applyAudioTransition", "params": {"clip": "@music-1", "edge": "out", "frames": 45}}
{"id": "clip.audioGain", "params": {"clips": ["@S01-02-1.6"], "mode": "set", "db": -8}}
```

| المطلوب | الخطوات |
|---|---|
| الموسيقى تخفت تحت الصوت | `essentialSound.setType {"clips": ["@voice"], "type": "dialogue"}`، و`"music"` لقطع الموسيقى؛ ثم `essentialSound.set {"clips": ["@music-1", "@music-2"], "values": {"ducking.reduceDb": -10, "ducking.fadeS": 0.3}}` (سالبة، والموجبة تلغي الخفوت)؛ ثم `essentialSound.generateDucking {"clips": ["@music-1", "@music-2"]}` |
| ذوبان بين مشهدين، أو إظلام بين فصلين | `sequence.applyVideoTransition {"clip": "@S02-01", "edge": "in", "frames": 12, "effect": "cross_dissolve"}`، أو `"dip_to_black"` |

القطع بين المشاهد هو الأصل، إلا وصلًا كُتب في «التحول». والذوبان يأخذ من آخر السابق وأول التالي أنفسهما، فيُنظر إلى منتصفه بـ`--look`.

```bash
python3 tools/film.py <video> --look 12.4,310      # يبني ويفحص ويُري هذه اللحظات، بلا تصدير
python3 tools/film.py <video> --version 1          # ثم التصدير
```

## 3. حزمة النشر

`publish/package-v<k>.md`: ثلاثة عناوين والموصى به، كل منها 100 حرف على الأكثر؛ ووصف، وفي آخره أزمنة الفصول كما في `publish/chapters.txt`؛ وثلاث لحظات للغلاف بأزمنتها. وملف الترجمة `publish/captions.srt` يصنعه التصدير.
