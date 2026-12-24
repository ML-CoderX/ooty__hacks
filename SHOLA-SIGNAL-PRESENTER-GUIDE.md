# Shola Signal

*Context for our Ooty Hacks project · Mission 02, Beyond the Canopy*

## What are we trying to do?

Imagine you’re studying which animals live in a forest. You can’t be there all day and night, so you leave out sound recorders and cameras that take pictures when something moves. When you come back, you have hours of audio and a folder full of photos. Those files can help you understand what lives there, when animals are active, and where to look next.

Our project helps with the work that starts **after the recordings come in**. Someone has to go through all that material and decide which parts are worth investigating.

## What’s the actual problem?

A forest recording can contain two birds calling at the same time, rain covering a quiet sound, or the same call repeated many times. A camera might take several photos as one animal passes. And when a sound is unfamiliar, it could be a bird the researcher wants to investigate, an unusual call from a common bird, or just background noise.

Imagine you only have time to check five clips today. If all five contain the same repeated sound, you’ve spent your time listening to one thing. If you pick the five clips that confuse an AI the most, you might spend the whole session listening to rain. The hard part is deciding **what deserves your attention first, and why**.

## What are we bringing to the table?

We built **Shola Signal**, an app that an ecologist can run on a laptop to sort through wildlife recordings and camera photos. Think of it as a first pass through the survey with a shortlist at the end.

1. **Give it the files.** The researcher adds audio, photos, and any details they have, such as where and when each file was recorded.
2. **Get an initial read.** The app suggests familiar species where it can. It also marks likely background noise, poor or unclear evidence, and unfamiliar sounds or images that could be interesting.
3. **See what to check first.** The app groups similar clips so repeated sounds take up less of the shortlist. It recommends up to five cases and makes room for an isolated observation when one is available.
4. **Open the evidence and make a decision.** The researcher can play the original clip, look at the photo, compare similar examples, and mark a case for investigation. The app saves that decision so the team can come back to it.

The person using it should be able to say, **“I know which clip to check next, I know why it was picked, and I can hear or see the evidence for myself.”** They might decide to revisit the site, collect a clearer recording, ask another expert, or keep the case open for later.

## One real example from our project

We have three recordings from the Western Ghats, numbered **0184, 0185, and 0186**. Their files carry the same annotations. An annotation is just a note that marks a particular part of a recording.

When we line up and compare the marked parts, the sound pattern is much clearer in 0184. That gives the researcher a practical first step. Listen to 0184 first, then check why the same notes appear on all three recordings before treating them as three separate encounters. The sound’s source is still unknown. The app helped us decide what to check next.

## Now the introduction you can say on stage

> Imagine leaving a recorder and a camera in a forest, then coming back to hours of sounds and hundreds of photos. Somewhere in all that footage, there might be something worth investigating. But you also have rain, animals calling at the same time, and the same sound turning up again and again. If you could check only five clips, which five would you pick?
>
> That’s the problem we built Shola Signal to solve. It’s a tool for field researchers that goes through wildlife recordings and camera photos, groups similar observations, and recommends a few cases to look at first. The researcher can open the original evidence and decide what to follow up on.
>
> I’ll show you what that looks like with three real recordings from the Western Ghats.

## What to show after the introduction

1. Open the [local app](http://127.0.0.1:8765/) using [Start-Shola.cmd](Start-Shola.cmd), select **Western Ghats · Field pack**, and click **Start tour**.
2. Show the three recordings. Play a few seconds of 0184 and one of the quieter examples. Explain that all three carry the same notes, then ask which one the audience would listen to first.
3. Show **Recurring patterns**. Point out that a group with 95 similar clips came from just two recordings. Then return to the review desk and show how a researcher can mark a case **Investigate**.

If the audio is hard to hear, use the same-scale sound plots for [0184](FieldPack/replay/0184.png), [0185](FieldPack/replay/0185.png), and [0186](FieldPack/replay/0186.png). Point to the clearer pattern in 0184.

## If someone asks for more detail

- **Is this a bird-identification app?** It can suggest bird species from sound and wildlife categories from photos. The main job is helping a researcher decide what to check next across a whole survey.
- **Does unfamiliar mean you found a new species?** It means the system found something worth a closer look that it couldn’t confidently match. A familiar animal can make an unfamiliar call. A researcher can use the clip to decide what evidence to collect next.
- **Can the camera tell you what made a sound?** A camera and a recorder at the same site with reliable times can give useful context about what happened nearby. The link used in the demo has staged timing. The real audio and photos came from separate collections.
- **Did the shortlist work?** On ten development examples where we hid one species score at a time, Shola’s picks included the target in two cases. The simplest low-confidence approach got zero when it could pick any unflagged clip. When it used the same unfamiliar clips as Shola, it got five. We have a working review tool and a concrete ranking problem to improve. [Evaluation report](docs/ai/reports/fieldpack-v4-evaluation-v1.md)

The mission brief sets out the challenge. The demo uses published Western Ghats sound recordings, Caltech camera-trap images, and separate rain samples. [Mission brief](PS2_BEYOND_THE_CANOPY.pdf) · [Data sources and credits](FieldPack/README.md)
