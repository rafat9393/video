---
name: vectorcraft-drawing
description: Draw in VectorCraft the elements that are lines and pure shapes, map borders, routes, emblems, ornaments, so that they stand beside photographs. Stage 03, when a chapter's elements table has «رسم».
---

# الرسم في VectorCraft

## 1. ما يُرسم

ما هو خط أو شكل نقي في أصله: حدود دولة، وطريق، وشبكة خريطة، وشعار، وختم، وزخرفة، وإطار وثيقة. لا يُرسم إنسان ولا مكان ولا شيء له خامة. وخط واحد يرسم نفسه يُكتب في سكربت المشهد بـ`line`، بلا رسم هنا.

الرسم يقف بين صور واقعية: حوافه نقية، وسماكاته تتفاوت، ولونه من ألوان الستايل، والمعدن والنقش والتوهج يأخذها من إضاءة المشهد في EffectCraft لا من تدرجات هنا.

حدود وطرق على خريطة تُرسم فوقها هي: `{"canvas": "<اسم عنصر الخريطة>"}`، وتُقرأ نقاطها من شبكتها: `python3 tools/images.py grid <video> C01 <name> --made`، ومع `--at` لموضع منها. وشعار أو ختم معروف بعينه تُتبع صورته الحقيقية، لا الذاكرة.

## 2. كيف

سكربت كل رسم `elements/<name>/drawing.jsonl`، سطر لكل خطوة، من الخلف إلى الأمام. الإحداثيات بالبكسل من أعلى يسار اللوح، وy إلى أسفل. وأي أمر آخر ومعطياته: `python3 tools/commands.py vectorcraft <كلمة>`.

```json
{"canvas": [1600, 1600]}
{"command": "path.create", "params": {"d": "M100 900 C200 700 380 640 540 720 S860 860 980 700 L980 1300 L100 1300 Z"}, "as": "shape"}
{"command": "paint.setFill", "params": {"color": "#rrggbb"}}
```

الشكل يخرج محددًا، فما بعده من ألوان وخصائص له. ولون التعبئة تأخذه الأشكال بعده حتى يتغير.

| المطلوب | الخطوات، والشكل محدد |
|---|---|
| شكل | `path.create {d}`، و`shape.rectangle` و`shape.ellipse {x, y, width, height}`، و`shape.polygon {cx, cy, radius, sides}`، و`shape.star {cx, cy, radius1, radius2, points}` |
| خط بلا تعبئة | `paint.setFill {"none": true}`، و`paint.setStroke {"color"}`، ثم `stroke.set {"weight": 6, "cap": "round", "join": "round"}`؛ ثم `paint.setStroke {"none": true, "defaultsOnly": true}` ليقف لما بعده |
| شكل مفرغ | المحيطان في `d` واحد: `"M… Z M… Z"`، ثم `path.setFillRule {"rule": "evenOdd"}` |

```bash
python3 tools/vectors.py <video> C01
```
