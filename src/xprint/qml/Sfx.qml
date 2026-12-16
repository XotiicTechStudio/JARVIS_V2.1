import QtQuick
import QtMultimedia

// Plays XPRINT's own sounds (made by xprint.core.sounds) unless sounds are off.
Item {
    id: sfx
    property bool muted: false
    property string folder: ""

    SoundEffect { id: s_power; source: sfx.folder ? sfx.folder + "/power.wav" : ""; volume: 0.55 }
    SoundEffect { id: s_core; source: sfx.folder ? sfx.folder + "/core.wav" : ""; volume: 0.5 }
    SoundEffect { id: s_assemble; source: sfx.folder ? sfx.folder + "/assemble.wav" : ""; volume: 0.5 }
    SoundEffect { id: s_reveal; source: sfx.folder ? sfx.folder + "/reveal.wav" : ""; volume: 0.5 }
    SoundEffect { id: s_tick; source: sfx.folder ? sfx.folder + "/tick.wav" : ""; volume: 0.4 }
    SoundEffect { id: s_warn; source: sfx.folder ? sfx.folder + "/warn.wav" : ""; volume: 0.45 }
    SoundEffect { id: s_shutdown; source: sfx.folder ? sfx.folder + "/shutdown.wav" : ""; volume: 0.55 }

    function play(name) {
        if (muted || !folder) return
        var m = { power: s_power, core: s_core, assemble: s_assemble, reveal: s_reveal,
                  tick: s_tick, warn: s_warn, shutdown: s_shutdown }
        if (m[name]) m[name].play()
    }
}
