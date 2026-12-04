# Which plan would teach a beginner better?

For each request, read the plans and note which you'd rather be guided by (or a tie), and why. Plans are in random order; the key is in blind_key.json. Don't open it until you're done.

## add a warm pad

### Plan 1

```
1. Open the ADD menu at the top  |  done: menu.open == True  [momentary]
   target: 'ADD' (menu, in toolbar)   why: ADD puts a new instrument (a plugin that makes sound) into the Channel Rack.
2. Choose FLEX from the list  |  done: grows(channel.names)  [momentary]  needs: menu.open == True
   target: 'FLEX' (menu_item, in menu)   why: FLEX is a synth with ready-made sounds, including pads.
3. Try pad presets; keep a warm one  |  done: (the user's Use this one: explore)
   target: -   why: Open FLEX's preset list, pick a pad and play a note with your keyboard to hear each one.
recap: New sounds come from instruments added to the Channel Rack; FLEX presets give you a pad in a click.
   [step 3 explore] options: ['Pads']  track: plugin.focused
```

### Plan 2

```
1. In Browser, open Plugin presets > Generators  |  done: (screenshot)  [momentary]
   target: -   why: Plugin presets are ready-made sounds; dragging one in adds an instrument already set up.
2. Try warm pads; drag one in  |  done: (the user's Use this one: explore)
   target: -   why: Click a preset in the Browser to hear it, then drag your favourite onto the Channel Rack (F6 shows it).
recap: New sounds come in as channels in the Channel Rack; presets from the Browser give you a finished sound to start from.
   [step 2 explore] options: ['Harmor > Pad > Soft & warm', 'Sytrus > Pad > Warm', 'Sawer > Xenos Soundworks > PD Warm Pad', 'PoiZone > Factory > PAD Warm Galaxy TC']  track: channel.selected_name
```

### Plan 3

```
1. Press F6 to open the Channel Rack  |  done: "channel_rack" in view.visible
   target: 'Channel Rack' (button, in toolbar)   why: The Channel Rack holds your instruments, one channel each.
2. Click + at the Channel Rack's bottom  |  done: menu.open == True  [momentary]
   target: -   why: The + opens the list of instrument plugins.
3. Choose FLEX  |  done: grows(channel.names)  [momentary]  needs: menu.open == True
   target: 'FLEX' (menu_item, in menu)   why: FLEX is a free preset player: it plays ready-made sounds called presets.
4. Try pads; keep one you like  |  done: (the user's Use this one: explore)
   target: -   why: Click the preset name at FLEX's top, open General Midi Library, and play a note after each pick. A pad is a soft, sustained background sound.
recap: New instruments come from the Channel Rack's +. FLEX loads ready-made presets, so you pick a sound by ear.
   [step 4 explore] options: ['Warm Pad', 'Halo Pad', 'Sweep Pad', 'Atmosphere']  track: channel.selected_name
```

Better: ____   Why: ____

## i want a chill lofi piano sound

### Plan 1

```
params: piano_track = lookup(channel.routes, "piano"), free_slot = index_of(mixer.slots, None) + 1
watch: ['channel.names']
1. Select Grand Piano in the Channel Rack  |  done: contains(channel.selected_name, "piano")  [momentary]
   target: -   why: Ctrl+L sends the selected channel to its own mixer track. Press F6 if the Channel Rack is hidden.
2. Click Insert 1 in the Mixer, press Ctrl+L  |  done: $piano_track > 0
   target: 'Insert 1' (strip, in mixer.strips)   why: The piano plays straight into Master; its own track lets effects touch only the piano.
3. Select Insert {piano_track}, the piano's track  |  done: mixer.selected == $piano_track
   target: 'Insert {piano_track}' (strip, in mixer.strips)   why: Effects go on the track you have selected.
   mistake: changed(mixer.selected) and mixer.selected != $piano_track -> That's {mixer.selected_name}. The piano is on Insert {piano_track}.
4. Click effect slot {free_slot}  |  done: menu.open == True  [momentary]
   target: 'Effect slot {free_slot}' (slot, in mixer.slots)   why: Each track has ten effect slots on the right of the Mixer.
5. Choose Fruity Reeverb 2  |  done: contains(mixer.slots, "Fruity Reeverb 2") and mixer.selected == $piano_track  needs: menu.open == True
   target: 'Fruity Reeverb 2' (menu_item, in menu)   why: A soft reverb gives the piano the roomy, dreamy lofi feel.
   mistake: grows(mixer.slots_used) and not contains(mixer.slots, "Fruity Reeverb 2") -> That's {plugin.focused}. Ctrl+Z undoes it.
6. Turn Wet up for a washy sound  |  done: changed(k("reverb.param.Wet level"))  [momentary]
   target: 'Wet level' (knob, in plugin:Fruity Reeverb 2)   why: Wet sets how much reverb you hear; lofi likes it generous.
plan mistake: "piano_roll" in view.focused -> That's the Piano Roll. Press F9 for the Mixer.
recap: Lofi piano comes from effects on the piano's own mixer track: a generous reverb softens it into the background.
```

### Plan 2

```
params: piano_track = lookup(channel.routes, "grand piano"), free_slot = index_of(mixer.slots, None) + 1
watch: ['channel.names']
1. Select Grand Piano in the Channel Rack  |  done: contains(channel.selected_name, "Grand Piano")  [momentary]
   target: -   why: Ctrl+L sends the selected channel to a mixer track. Press F6 if the Channel Rack is hidden.
2. Click Insert 1, then press Ctrl+L  |  done: $piano_track > 0  needs: contains(channel.selected_name, "Grand Piano")
   target: 'Insert 1' (strip, in mixer.strips)   why: The piano plays straight into Master. Its own Insert lets the lofi effect touch only the piano.
3. Select Insert {piano_track}, the piano's track  |  done: mixer.selected == $piano_track
   target: 'Insert {piano_track}' (strip, in mixer.strips)   why: Effects go on the track that's selected.
   mistake: changed(mixer.selected) and mixer.selected != $piano_track -> That's {mixer.selected_name}. The piano is on Insert {piano_track}.
4. Click effect slot {free_slot}  |  done: menu.open == True  [momentary]
   target: 'Effect slot {free_slot}' (slot, in mixer.slots)   why: Each track has ten effect slots, on the right of the Mixer.
5. Choose Vintage Chorus  |  done: contains(mixer.slots, "Vintage Chorus") and mixer.selected == $piano_track  needs: menu.open == True
   target: 'Vintage Chorus' (menu_item, in menu)   why: A warm, wobbly chorus like old tape and synths: the heart of lofi keys.
   mistake: grows(mixer.slots_used) and not contains(mixer.slots, "Vintage Chorus") -> That's {plugin.focused}. Ctrl+Z undoes it.
6. Try chorus presets; keep one you like  |  done: (the user's Use this one: explore)
   target: -   why: A preset is a saved setting. Play the piano and step through them with the plugin's preset arrows.
plan mistake: "piano_roll" in view.focused -> That's the Piano Roll. Press F9 for the Mixer.
recap: Lofi warmth comes from effects on the piano's own mixer track; a vintage chorus adds that tape-like wobble.
   [step 6 explore] options: ['Juno 106 Mode I', 'Juno 106 Mode II', 'Juno 6 Mode I', 'Vintage Shaper', 'Crystal Twister']  track: -
```

### Plan 3

```
1. Press F6 to open the Channel Rack  |  done: "channel_rack" in view.visible  [momentary]
   target: -   why: The Channel Rack holds your instruments, one row (channel) each.
2. Click + at the Channel Rack's bottom  |  done: menu.open == True  [momentary]
   target: -   why: The + opens the list of instrument plugins you can add.
3. Choose Sakura  |  done: grows(channel.names)  [momentary]  needs: menu.open == True
   target: 'Sakura' (menu_item, in menu)   why: Sakura has soft, dusty keyboard presets (a preset is a saved sound) that suit lofi.
4. Try Keyboard presets; keep one you like  |  done: (the user's Use this one: explore)
   target: -   why: Open Sakura's presets menu in its title bar, pick one from Keyboard, and play a few notes on your keyboard to hear it.
recap: Lofi piano is about soft, worn-sounding keys: add an instrument from the Channel Rack's + and audition its presets by ear.
   [step 4 explore] options: ['KBD Foggy Grand Piano FG', 'KBD Dusty Rhodes MKII FG', 'KBD Taped EP FG', 'KBD Live at the EP FG']  track: plugin.focused
```

Better: ____   Why: ____

## make a simple beat with a kick and a snare

### Plan 1

```
1. Press F6 to open the Channel Rack  |  done: "channel_rack" in view.visible
   target: -   why: The Channel Rack holds one row (channel) per sound, with step buttons for beats.
2. Drag a kick from Packs > Drums > Kicks  |  done: contains_text(channel.names, "kick")
   target: -   why: Dropping a sample onto the Channel Rack makes a new channel for it. Click a sample to hear it first.
3. Drag a snare from Packs > Drums > Snares  |  done: contains_text(channel.names, "snare")
   target: -   why: A snare on the off-beats answers the kick; click samples in the Browser to preview them.
4. Click kick steps 1, 5, 9 and 13  |  done: (screenshot)  [momentary]
   target: -   why: Each of the 16 step buttons is a sixteenth note; kicks on every beat give a steady pulse.
5. Click snare steps 5 and 13  |  done: (screenshot)  [momentary]
   target: -   why: Snares on beats 2 and 4 make the classic backbeat.
6. Press Space to hear the beat  |  done: transport.playing == 1  [momentary]
   target: -   why: With PAT selected, Space loops the pattern you just made.
recap: A beat is samples on the Channel Rack's step buttons: kick on every beat, snare on 2 and 4.
```

### Plan 2

```
1. Open the Channel Rack (F6)  |  done: "channel_rack" in view.visible
   target: -   why: The Channel Rack holds your instruments and their step buttons.
2. Drag a kick from Browser Drums into the Rack  |  done: contains_text(channel.names, "kick")
   target: -   why: Dropping a sample on the Rack makes a new channel that plays it.
3. Drag a snare from Browser Snares into the Rack  |  done: contains_text(channel.names, "snare")
   target: -   why: A second channel gives the beat its backbeat.
4. Click kick steps 1, 5, 9, 13  |  done: (screenshot)  [momentary]
   target: -   why: Each step is a sixteenth note; these four make a steady four-on-the-floor kick.
5. Click snare steps 5 and 13  |  done: (screenshot)  [momentary]
   target: -   why: The snare on beats 2 and 4 is the classic backbeat.
6. Press Space to play  |  done: transport.playing == 1  [momentary]
   target: -   why: Hear the pattern loop and tweak steps while it plays.
recap: Beats start in the Channel Rack: one channel per sound, and you light up steps where each should hit.
```

### Plan 3

```
1. Press F6 to open the Channel Rack  |  done: "channel_rack" in view.visible
   target: -   why: The Channel Rack holds your sounds and their step buttons for beats.
2. Drag a kick from Packs > Drums > Kicks  |  done: contains_text(channel.names, "kick")
   target: -   why: Dragging a sample from the Browser onto the Channel Rack makes it a new channel. Click a sample to hear it first.
3. Drag a snare from Packs > Drums > Snares  |  done: contains_text(channel.names, "snare")
   target: -   why: A snare on beats 2 and 4 answers the kick; click samples to audition them.
4. Click kick steps 1,5,9,13; snare 5,13  |  done: (screenshot)  [momentary]
   target: -   why: Each step button is a sixteenth note; lit steps play. Kick on every beat, snare on beats 2 and 4.
5. Press Space to play the beat  |  done: transport.playing == 1  [momentary]
   target: -   why: Space starts and stops playback so you can hear the pattern loop.
recap: A beat is samples in the Channel Rack plus lit step buttons: kick on the beats, snare on 2 and 4.
```

Better: ____   Why: ____

## add an 808 bass

### Plan 1

```
1. Open Instruments > Bass in the Browser  |  done: (screenshot)  [momentary]
   target: 'Bass' (list_item, in -)   why: The Browser on the left lists FL's instruments and presets by type.
2. Drag an 808 bass onto the Playlist  |  done: contains_text(channel.names, "808")
   target: -   why: Dropping a preset or sample from the Browser adds it as a new channel. Pick one with 808 in its name; click it first to hear it.
   mistake: grows(channel.names) and not contains_text(channel.names, "808") -> That isn't an 808. Ctrl+Z, then pick one named 808.
recap: New sounds come from the Browser: drag a preset or sample in and FL makes it a channel.
```

### Plan 2

```
1. Open the Channel Rack (F6)  |  done: "channel_rack" in view.visible  [momentary]
   target: 'Channel Rack' (button, in toolbar)   why: The Channel Rack holds your instruments; new ones are added there.
2. Click + at the Channel Rack's bottom  |  done: menu.open == True  [momentary]
   target: -   why: The + button lists every instrument plugin you can add.
3. Choose FLEX  |  done: contains(channel.names, "FLEX")  needs: menu.open == True
   target: 'FLEX' (menu_item, in menu)   why: FLEX is a free preset player; its Mobile Tuned 808 Bass pack has ready 808s.
   mistake: grows(channel.names) and not contains(channel.names, "FLEX") -> That added another instrument. Ctrl+Z, then pick FLEX.
4. Try 808 presets; keep one you like  |  done: (the user's Use this one: explore)
   target: -   why: Open FLEX's preset browser, pick Mobile Tuned 808 Bass, and click presets while pressing keys to hear them.
recap: Instruments are added with the Channel Rack's + button. FLEX's 808 pack gives you tuned 808 basses ready to play.
   [step 4 explore] options: ['808 Clean', '808 Boosted', '808 Driven', '808 Distorted', '808 Bounced']  track: -
```

### Plan 3

```
1. Press F6 to open the Channel Rack  |  done: "channel_rack" in view.visible
   target: -   why: The Channel Rack holds your instruments, one channel each.
2. Click + at the Channel Rack's bottom  |  done: menu.open == True  [momentary]
   target: -   why: The + lists instrument plugins; picking one adds a channel.
3. Choose FLEX  |  done: grows(channel.names)  [momentary]  needs: menu.open == True
   target: 'FLEX' (menu_item, in menu)   why: FLEX is a free preset player with an 808 bass pack installed.
4. Try 808 presets; keep one you like  |  done: (the user's Use this one: explore)
   target: -   why: An 808 is a deep, tuned bass drum used as bass. Click the preset name at the top of FLEX, open Mobile Tuned 808 Bass, and play a low note after each.
recap: New instruments come from the Channel Rack's +. FLEX's Mobile Tuned 808 Bass pack gives ready-made 808s you pick by ear.
   [step 4 explore] options: ['808 Clean', '808 Boosted', '808 Driven', '808 Distorted', '808 Bounced']  track: channel.selected_name
```

Better: ____   Why: ____

## make the piano sound like it's in a big hall

### Plan 1

```
RECIPE: fl_reverb
```

### Plan 2

```
RECIPE: fl_reverb
```

### Plan 3

```
RECIPE: fl_reverb
```

Better: ____   Why: ____

## add a pluck and play a short melody with it

### Plan 1

```
1. Press F6 to open the Channel Rack  |  done: "channel_rack" in view.visible  [momentary]
   target: -   why: The Channel Rack holds your instruments, one channel each.
2. Click + at the Channel Rack's bottom  |  done: menu.open == True  [momentary]
   target: -   why: The + lists instrument plugins; picking one adds a channel.
3. Choose FLEX  |  done: grows(channel.names)  [momentary]  needs: menu.open == True
   target: 'FLEX' (menu_item, in menu)   why: FLEX is a free preset player with a pack of pluck sounds.
4. Try plucks; keep one you like  |  done: (the user's Use this one: explore)
   target: -   why: A pluck is a short, sharp note. Click the preset name in FLEX, open Mobile Synth Pluck, and play a key on each.
5. Press F7 to open the Piano Roll  |  done: "piano_roll" in view.visible  [momentary]
   target: -   why: The Piano Roll is where you draw notes for the selected channel.
6. Click in a few notes, then press Space  |  done: transport.playing == 1  [momentary]
   target: -   why: Left-click draws a note, right-click deletes; short notes at different pitches make a melody.
recap: Add an instrument with the Channel Rack's +, pick a sound by ear, then draw notes in the Piano Roll and press Space to hear them.
   [step 4 explore] options: ['Synpluck Classic', 'Synpluck Crystal', 'Synpluck Bubble', 'Synpluck Blip', 'Synpluck Body']  track: channel.selected_name
```

### Plan 2

```
1. Open the Channel Rack (press F6)  |  done: "channel_rack" in view.visible  [momentary]
   target: 'Channel Rack' (button, in toolbar)   why: Instruments live as channels in the Channel Rack.
2. Click the + under the channels  |  done: menu.open == True  [momentary]
   target: -   why: The + button lists instruments you can add.
3. Choose FLEX  |  done: len(channel.names) > 2  [momentary]  needs: menu.open == True
   target: 'FLEX' (menu_item, in menu)   why: FLEX is a preset instrument with ready-made pluck sounds.
4. Try pluck presets; keep one you like  |  done: (the user's Use this one: explore)
   target: -   why: Click FLEX's preset name, browse the Plucks category, and press keys to hear each.
5. Open the Piano Roll (press F7)  |  done: "piano_roll" in view.visible  [momentary]
   target: 'Piano roll' (button, in toolbar)   why: The Piano Roll is where you draw notes for the selected channel.
6. Click in a few short notes  |  done: (screenshot)  [momentary]
   target: -   why: Each click places a note; higher rows are higher pitches.
7. Press Space to play  |  done: transport.playing == 1  [momentary]
   target: -   why: Space starts and stops playback of the pattern.
recap: Add an instrument from the Channel Rack, pick a sound, then draw notes in its Piano Roll and press Space.
   [step 4 explore] options: ['Plucks']  track: plugin.focused
```

### Plan 3

```
1. Open the Channel Rack (press F6)  |  done: "channel_rack" in view.visible  [momentary]
   target: 'Channel Rack' (button, in toolbar)   why: The Channel Rack holds your instruments; new sounds are added there.
2. Click + at the Channel Rack's bottom  |  done: menu.open == True  [momentary]
   target: -   why: The + button lists every instrument plugin you can add.
3. Choose Plucked!  |  done: contains(channel.names, "Plucked!")  needs: menu.open == True
   target: 'Plucked!' (menu_item, in menu)   why: Plucked! is a simple built-in instrument that sounds like a plucked string.
   mistake: grows(channel.names) and not contains(channel.names, "Plucked!") -> That's another instrument. Ctrl+Z, then pick Plucked!.
4. Click the Plucked! channel to select it  |  done: channel.selected_name == "Plucked!"  [momentary]
   target: -   why: Your computer keyboard plays whichever channel is selected.
5. Play a few notes on keys Z to M  |  done: (screenshot)  [momentary]
   target: -   why: With typing keyboard to piano on, the bottom letter row plays notes; short taps sound plucky.
recap: Add instruments with + in the Channel Rack, select one, and play it from your computer keyboard.
```

Better: ____   Why: ____

## send the piano to its own mixer track and add a delay

### Plan 1

```
params: piano_track = lookup(channel.routes, "piano"), free_slot = index_of(mixer.slots, None) + 1
watch: ['channel.names']
1. Open the Mixer  |  done: "mixer" in view.shown
   target: 'View mixer' (button, in toolbar)   why: Mixer tracks and their effect slots live here. F9 opens it.
2. Select Grand Piano in the Channel Rack  |  done: contains(channel.selected_name, "piano")  [momentary]
   target: -   why: Ctrl+L routes the selected channel. Press F6 if the Channel Rack is hidden.
3. Click Insert 1, then press Ctrl+L  |  done: $piano_track > 0  needs: contains(channel.selected_name, "piano")
   target: 'Insert 1' (strip, in mixer.strips)   why: The piano plays straight into Master now. Its own Insert lets effects touch only the piano.
4. Select Insert {piano_track}, the piano's track  |  done: mixer.selected == $piano_track
   target: 'Insert {piano_track}' (strip, in mixer.strips)   why: Effects go on the selected track's slots.
   mistake: changed(mixer.selected) and mixer.selected != $piano_track -> That's {mixer.selected_name}. The piano is on Insert {piano_track}.
5. Click effect slot {free_slot}  |  done: menu.open == True  [momentary]
   target: 'Effect slot {free_slot}' (slot, in mixer.slots)   why: Each track has ten effect slots, on the Mixer's right side.
6. Choose Fruity Delay 3  |  done: contains(mixer.slots, "Fruity Delay 3") and mixer.selected == $piano_track  needs: menu.open == True
   target: 'Fruity Delay 3' (menu_item, in menu)   why: A delay repeats the sound as echoes; Delay 3 ships with FL.
   mistake: grows(mixer.slots_used) and not contains(mixer.slots, "Fruity Delay 3") -> That's {plugin.focused}. Ctrl+Z undoes it.
plan mistake: "piano_roll" in view.focused -> That's the Piano Roll. Press F9 for the Mixer.
recap: Give an instrument its own mixer track with Ctrl+L, then effects in that track's slots touch only it.
```

### Plan 2

```
params: piano_track = lookup(channel.routes, "piano"), free_slot = index_of(mixer.slots, None) + 1
watch: ['channel.names']
1. Select Grand Piano in the Channel Rack  |  done: contains(channel.selected_name, "piano")  [momentary]
   target: -   why: Ctrl+L routes the selected channel. Press F6 if the Channel Rack is hidden.
2. Click Insert 1, then press Ctrl+L  |  done: $piano_track > 0  needs: contains(channel.selected_name, "piano")
   target: 'Insert 1' (strip, in mixer.strips)   why: The piano plays straight into Master; Ctrl+L gives it its own track so effects touch only the piano.
3. Select Insert {piano_track}, the piano's track  |  done: mixer.selected == $piano_track
   target: 'Insert {piano_track}' (strip, in mixer.strips)   why: Effects go on the selected track.
   mistake: changed(mixer.selected) and mixer.selected != $piano_track -> That's {mixer.selected_name}. The piano is on Insert {piano_track}.
4. Click effect slot {free_slot} on the right  |  done: menu.open == True  [momentary]
   target: 'Effect slot {free_slot}' (slot, in mixer.slots)   why: Each track has ten effect slots on the right of the Mixer.
5. Choose Fruity Delay 3  |  done: contains_text(mixer.slots, "delay") and mixer.selected == $piano_track  needs: menu.open == True
   target: 'Fruity Delay 3' (menu_item, in menu)   why: A delay repeats the sound as echoes; this one ships with FL.
   mistake: grows(mixer.slots_used) and not contains_text(mixer.slots, "delay") -> That's {plugin.focused}, not a delay. Ctrl+Z undoes it.
plan mistake: "piano_roll" in view.focused -> That's the Piano Roll. Press F9 for the Mixer.
recap: Give an instrument its own mixer track with Ctrl+L, then effects in that track's slots affect only it.
```

### Plan 3

```
params: piano_track = lookup(channel.routes, "piano"), free_slot = index_of(mixer.slots, None) + 1
watch: ['channel.names']
1. Select Grand Piano in the Channel Rack  |  done: contains(channel.selected_name, "piano")  [momentary]
   target: -   why: A channel is one instrument row; Ctrl+L routes the selected one. Press F6 to show the Channel Rack.
2. Click Insert 1 in the Mixer, press Ctrl+L  |  done: $piano_track > 0
   target: 'Insert 1' (strip, in mixer.strips)   why: An insert is a Mixer track. Ctrl+L sends the selected channel to it, so effects there touch only the piano.
3. Select Insert {piano_track}, the piano's track  |  done: mixer.selected == $piano_track
   target: 'Insert {piano_track}' (strip, in mixer.strips)   why: The effect slots on the right belong to the selected track.
   mistake: changed(mixer.selected) and mixer.selected != $piano_track -> That's {mixer.selected_name}. The piano is on Insert {piano_track}.
4. Click effect slot {free_slot}  |  done: menu.open == True  [momentary]
   target: 'Effect slot {free_slot}' (slot, in mixer.slots)   why: A slot holds one effect; clicking it lists the effects.
5. Choose Fruity Delay 3  |  done: contains(mixer.slots, "Fruity Delay 3") and mixer.selected == $piano_track  needs: menu.open == True
   target: 'Fruity Delay 3' (menu_item, in menu)   why: A delay repeats the sound as echoes.
   mistake: grows(mixer.slots_used) and not contains_text(mixer.slots, "delay") -> That's {plugin.focused}, not a delay. Ctrl+Z undoes it.
plan mistake: "piano_roll" in view.focused -> That's the Piano Roll. Press F9 for the Mixer.
recap: Route a channel to its own insert with Ctrl+L, then effects in that insert's slots affect only it.
```

Better: ____   Why: ____

## make my drums punchier

### Plan 1

```
QUESTION: Which channel holds your drums? I only see Sampler and Grand Piano.  choices: ['Sampler', "I haven't added drums yet"]
```

### Plan 2

```
QUESTION: I don't see a drum channel. Which channel holds your drums?  choices: ['Sampler', 'Grand Piano', "I haven't added drums yet"]
```

### Plan 3

```
QUESTION: I don't see a drum channel. Which channel holds your drums?  choices: ['Sampler', 'Grand Piano', "I haven't added drums yet"]
```

Better: ____   Why: ____
