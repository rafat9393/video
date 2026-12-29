---
name: photocraft-pictures
description: Put a picture right in PhotoCraft before it is cut out, take away what does not belong, complete what it hid, repair an old or compressed photograph, bring its colours near; and cut hair from a busy background. Stage 03, for a picture that needs it.
---

# إصلاح الصور في PhotoCraft

لصورة فيها عيب يُرى بالحجم الذي ستُعرض به، لا لكل عنصر. ما سلم يذهب إلى القص مباشرة، وصورة مولّدة معيبة تُولَّد من جديد.

ما هو عيب في الصورة يُصلح هنا مرة، فيصلح في كل مشهد هي فيه. وما يخص المشهد، ضوؤه وظله ولونه العام وحبيباته، في EffectCraft.

الخطوات في `elements/<name>/photo.jsonl` على نسخة من الصورة، فتغيير سطر يعيدها كلها من الأصل. صيغتها في `tools/photo.py --help`، والمواضع من `python3 tools/images.py grid <video> C01 <name>`.

```bash
python3 tools/photo.py <video> C01 <name>          # قبل وبعد
python3 tools/images.py cut <video> C01            # ثم القص مما خرج
```

## 1. العيب وسطره

بهذا الترتيب: ما يُمحى، ثم التلف، ثم الحبيبات، ثم اللون. فما يُملأ يأخذ حبيبات ما حوله قبل أن تتغير، ويتغير معه.

| العيب | السطر |
|---|---|
| شيء دخيل، أو كتابة فوق الصورة | `remove` بمحيط أوسع منه قليلًا من كل جهة، ومعه ظله |
| خدش، وثنية، وبقعة | `remove` بـ`size` أعرض منها قليلًا، نقطة عند كل انعطاف؛ والمتجاورة في قائمة واحدة |
| ما وراء شيء في خلفية حقيقية | `remove` عليه في صورة الخلفية، حين يكون حوله نسيج يمتد: سماء، وجدار، ورمل. وما له بناء يُكمَّل، أو يأخذ ربع الصورة، فللمولّد |
| ما تحت جزء سيتحرك فينكشف | الصورة نفسها عنصرًا ثانيًا، والجزء ممحو فيها بـ`remove`: على مقاس الأولى تمامًا، فيأخذها المشهد `under` |
| غبار ونقط كثيرة | `filter.noise.dustAndScratches`: `radius` أصغر ما تذهب به، من 1، ثم `threshold` يُرفع ما بقيت ذاهبة. و`"not"` على الوجه والكتابة |
| حبيبات، وكتل ضغط | `filter.noise.reduceNoise`: `strength` من 3 إلى 6، و`preserveDetails` فوق 50، و`"removeJpegArtifact": true` لما ضُغط. تُخفف ولا تُمحى، فالمشهد كله يأخذ حبيبات واحدة |
| باهتة بلا أسود ولا أبيض | `image.adjustments.levels {"inBlack": …, "inWhite": …, "gamma": …}`، أو `image.autoContrast` |
| مائلة إلى لون، كصورة اصفرّت | `image.autoColor`؛ وإن بالغ فـ`levels` لكل قناة: `{"red": {"inWhite": …}, "blue": {…}}` |
| ألوانها وضوؤها بعيدان عن مشهدها | `match` بصورة المشهد، و`"in"` حول الشيء نفسه؛ و`fade` يُنقص حتى تقرب ولا تصير مصبوغة |
| هالة حول صورة وصلت مقصوصة شفافة | `layer.matting.removeWhiteMatte`، أو `layer.matting.removeBlackMatte`، أو `layer.matting.defringe {"width": 1}` لهالة ملونة |

وأي أمر آخر ومعطياته: `python3 tools/commands.py photocraft <كلمة>`.

## 2. شعر وقماش على خلفية مزدحمة

بعد قص العنصر، حين تأكل حافته الخصل أو تترك معها ما وراءها:

```bash
python3 tools/images.py cut <video> C01 <name> --hair "x,y x,y …" --brush 60
```

الضربة على الخصل البارزة نفسها، وعرضها يصل من داخل الشعر إلى ما وراء أطرافها. ولا تمر على حافة صلبة كوجه أو كتف: تشف. ولكل جهة من الشعر ضربتها حين يختلف ما وراءها. وهي تفرّق بين الشعر وما وراءه باللون، فإن تشابها قُصّت الخصل الطائرة بـ`--outline` على كتلة الشعر.

## 3. ما لا يُفعل

- **وجه إنسان حقيقي وجسده**: لا `remove` عليهما ولا على خدش يمر بهما، بل نسخة أسلم؛ وغير ذلك لهما الضوء واللون والحبيبات (`rules/DESIGN.md` §2).
- **علامة مائية** لا تُمحى: تُؤخذ نسخة بلا علامة.
- **الحجم** لا يُصلح هنا: التكبير لا يزيد تفصيلًا.
- **`remove` ينقل مما حوله ولا يعرف ما يملؤه**: لا يكمل جسدًا ناقصًا ولا بناء. ولا ملء مولّد في PhotoCraft.
- **`select.subject` و`select.object` و`layer.removeBackground`** تخمّن باللون: التحديد لـSAM 3 أو للمحيط. و`edit.contentAwareFill` نسيجه أضعف من `remove`.
