import QtQuick
import QtQuick.Controls

// A list whose rows have ids. New rows leave the others alone, so that nobody who reads
// or chooses a row loses their place. Delegates take `key` and look their row up in `byId`.
// Rows that name a `group` can be shown in sections.
ListView {
    id: root
    property var rows: []
    property var byId: ({})
    property var latest: ({})
    property string shown: ""

    function update() {
        const text = JSON.stringify(rows)
        if (text === shown) return  // Nothing to do, and a row that goes still needs its data.
        shown = text
        const found = {}
        rows.forEach(row => found[row.id] = row)
        byId = Object.assign({}, latest, found)  // A removed row still shows while it goes.
        latest = found
        for (let old = keys.count - 1; old >= 0; --old)
            if (!found[keys.get(old).key]) keys.remove(old)
        rows.forEach((row, place) => {
            let at = place
            while (at < keys.count && keys.get(at).key !== row.id) ++at
            if (at === keys.count) keys.insert(place, { key: row.id, group: "" })
            else if (at !== place) keys.move(at, place, 1)
            keys.setProperty(place, "group", row.group ?? "")
        })
    }

    clip: true; boundsBehavior: Flickable.StopAtBounds
    activeFocusOnTab: true
    Accessible.role: Accessible.List
    ScrollBar.vertical: ScrollBar {}
    model: ListModel { id: keys }
    onRowsChanged: update()
}
