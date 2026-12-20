import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: root
    visible: true
    width: 1180; height: 720
    title: "Velocity Download Manager"
    color: backend.dark ? "#14171f" : "#f4f6fa"
    property color fg: backend.dark ? "#e8ebf2" : "#1c2230"
    property color card: backend.dark ? "#1d222e" : "#ffffff"
    property color muted: backend.dark ? "#9aa4b8" : "#5a6579"
    property color accent: "#2f6fed"

    RowLayout {
        anchors.fill: parent
        spacing: 0

        // Sidebar navigation
        Rectangle {
            Layout.preferredWidth: 220
            Layout.fillHeight: true
            color: backend.dark ? "#191e29" : "#ffffff"
            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 14
                spacing: 6
                Label { text: "VelocityDM"; font.pixelSize: 22; font.bold: true; color: root.fg }
                Label { text: "Ultimate Edition 4.1"; color: root.muted; font.pixelSize: 12 }
                Item { Layout.preferredHeight: 12 }
                Repeater {
                    model: ["Overview","All Downloads","Active Downloads","Queued Downloads",
                            "Paused Downloads","Completed Downloads","Failed Downloads",
                            "Categories","Download Queues","Scheduler","Media Downloads",
                            "Browser Integration","Bandwidth Monitor","Download History",
                            "Settings","About"]
                    delegate: Button {
                        Layout.fillWidth: true
                        text: modelData
                        flat: true
                        highlighted: backend.page === modelData
                        onClicked: backend.setPage(modelData)
                        contentItem: Label {
                            text: parent.text
                            color: parent.highlighted ? "white" : root.fg
                            verticalAlignment: Text.AlignVCenter
                        }
                        background: Rectangle {
                            radius: 8
                            color: parent.highlighted ? root.accent : "transparent"
                        }
                    }
                }
                Item { Layout.fillHeight: true }
                Button {
                    text: backend.dark ? "☀ Light theme" : "🌙 Dark theme"
                    Layout.fillWidth: true
                    onClicked: backend.toggleTheme()
                }
            }
        }

        // Main area
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            anchors.margins: 18
            spacing: 14

            RowLayout {
                Layout.fillWidth: true
                Label {
                    text: backend.page
                    font.pixelSize: 26; font.bold: true; color: root.fg
                    Layout.fillWidth: true
                }
                TextField {
                    placeholderText: "Search downloads…"
                    Layout.preferredWidth: 200
                    onTextChanged: backend.setSearch(text)
                }
                TextField {
                    id: urlField
                    placeholderText: "Paste a download URL…"
                    Layout.preferredWidth: 340
                    onAccepted: { backend.addUrl(text); text = "" }
                }
                Button {
                    text: "＋ Add"
                    highlighted: true
                    onClicked: { backend.addUrl(urlField.text); urlField.text = "" }
                }
            }

            // Stat cards
            RowLayout {
                Layout.fillWidth: true
                spacing: 12
                Repeater {
                    model: [
                        {t: "SPEED", v: backend.speedText},
                        {t: "ACTIVE", v: backend.activeCount},
                        {t: "QUEUED", v: backend.queuedCount},
                        {t: "COMPLETED", v: backend.completedCount},
                        {t: "TOTAL", v: backend.totalText}
                    ]
                    delegate: Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 84
                        radius: 12
                        color: root.card
                        border.color: Qt.rgba(0.5,0.55,0.65,0.25)
                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: 12
                            Label { text: modelData.t; color: root.muted; font.pixelSize: 11 }
                            Label { text: modelData.v; color: root.fg; font.pixelSize: 22; font.bold: true }
                        }
                    }
                }
            }

            // Download list / About
            StackLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                currentIndex: backend.page === "About" ? 1 : (backend.page === "Settings" || backend.page === "Bandwidth Monitor" || backend.page === "Browser Integration") ? 2 : 0

                ListView {
                    id: list
                    clip: true
                    spacing: 8
                    model: backend.downloads
                    delegate: Rectangle {
                        width: list.width
                        height: 76
                        radius: 12
                        color: root.card
                        border.color: Qt.rgba(0.5,0.55,0.65,0.25)
                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: 12; spacing: 4
                            RowLayout {
                                Layout.fillWidth: true
                                Label { text: modelData.filename; color: root.fg; font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight }
                                Label { text: modelData.status; color: root.muted }
                                Button { text: "⏸"; flat: true; onClicked: backend.pause(modelData.id) }
                                Button { text: "▶"; flat: true; onClicked: backend.resume(modelData.id) }
                                Button { text: "✖"; flat: true; onClicked: backend.cancel(modelData.id) }
                            }
                            ProgressBar {
                                Layout.fillWidth: true
                                from: 0; to: 100; value: modelData.progress
                            }
                            Label {
                                text: modelData.detail
                                color: root.muted; font.pixelSize: 12
                            }
                        }
                    }
                    Label {
                        anchors.centerIn: parent
                        visible: list.count === 0
                        text: "No downloads yet — paste a URL above to get started."
                        color: root.muted; font.pixelSize: 15
                    }
                }

                ColumnLayout {
                    spacing: 8
                    Label { text: "Velocity Download Manager"; font.pixelSize: 30; font.bold: true; color: root.fg; Layout.alignment: Qt.AlignHCenter }
                    Label { text: "Version 4.1.0 · Ultimate Edition"; color: root.muted; Layout.alignment: Qt.AlignHCenter }
                    Label { text: "Developed by Shohan Khan"; color: root.fg; font.pixelSize: 16; Layout.alignment: Qt.AlignHCenter }
                    Label { text: "helloiamshohan@gmail.com"; color: root.accent; Layout.alignment: Qt.AlignHCenter }
                    Label { text: "Copyright © 2026 Shohan Khan. All rights reserved."; color: root.muted; Layout.alignment: Qt.AlignHCenter }
                }

                ColumnLayout {
                    spacing: 12
                    Label { text: backend.page; font.pixelSize: 20; font.bold: true; color: root.fg }
                    Label { text: "Current speed: " + backend.speedText; color: root.fg }
                    Label { text: "Active: " + backend.activeCount + " · Queued: " + backend.queuedCount + " · Completed: " + backend.completedCount; color: root.muted }
                    RowLayout {
                        Label { text: "Global speed limit (KB/s, 0 = unlimited):"; color: root.fg }
                        TextField {
                            text: backend.speedLimitKbps
                            validator: IntValidator { bottom: 0 }
                            onEditingFinished: backend.setSpeedLimit(parseInt(text) || 0)
                        }
                    }
                    Label {
                        text: "Browser integration: load the bundled browser-extension folder in Chrome/Edge/Brave (fixed ID pgmkhpbgfkknnoljdlclepeoepkcblfp) or Firefox; the installer registers the Native Messaging host automatically. Bridge authentication token is generated per install."
                        color: root.muted; wrapMode: Text.WordWrap; Layout.fillWidth: true
                    }
                    Item { Layout.fillHeight: true }
                }
            }
        }
    }
}
