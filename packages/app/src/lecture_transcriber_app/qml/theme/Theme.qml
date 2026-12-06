pragma Singleton
import QtQuick

// Design tokens from the Figma file "Lecture Transcriber UI" (Foundations page).
// A new theme is one more entry in `palettes`; controls and pages read only the properties below.
QtObject {
    property string theme: "neutral"
    property string mode: "system"  // "system", "light" or "dark"; Main.qml binds it to the setting
    property string scrollSpeed: "normal"  // "slow", "normal", "fast" or "very_fast"; Main.qml binds it
    // How many times as far as the fingers move a touchpad scrolls.
    readonly property real touchpadFactor: ({ slow: 1.5, normal: 2.5, fast: 4, very_fast: 6 })[scrollSpeed] || 2.5
    readonly property bool dark: mode === "dark"
        || (mode === "system" && Application.styleHints.colorScheme === Qt.ColorScheme.Dark)

    readonly property var palettes: ({
        neutral: {
            light: {
                bgApp: "#FFFFFF", bgSidebar: "#F8F9FA", bgSurface: "#F8F9FA",
                bgSurfaceHover: "#F1F3F5", bgSelected: "#EDF2FF", bgInput: "#FFFFFF",
                borderDefault: "#E9ECEF", borderStrong: "#DEE2E6",
                textPrimary: "#16181B", textSecondary: "#495057", textTertiary: "#868E96",
                textOnAccent: "#FFFFFF",
                accent: "#3B5BDB", accentHover: "#364FC7", accentSubtle: "#DBE4FF",
                danger: "#E03131", dangerSubtle: "#FFF5F5",
                success: "#2F9E44", successSubtle: "#EBFBEE",
                warning: "#E67700", warningSubtle: "#FFF9DB",
                record: "#FA5252", scrim: "#800F1114"
            },
            dark: {
                bgApp: "#0F1114", bgSidebar: "#16181B", bgSurface: "#16181B",
                bgSurfaceHover: "#212529", bgSelected: "#1B2A5E", bgInput: "#0F1114",
                borderDefault: "#212529", borderStrong: "#343A40",
                textPrimary: "#F1F3F5", textSecondary: "#ADB5BD", textTertiary: "#868E96",
                textOnAccent: "#0F1114",
                accent: "#748FFC", accentHover: "#4C6EF5", accentSubtle: "#1B2A5E",
                danger: "#FF6B6B", dangerSubtle: "#3A1518",
                success: "#51CF66", successSubtle: "#12301A",
                warning: "#FCC419", warningSubtle: "#3A2D0A",
                record: "#FA5252", scrim: "#99000000"
            }
        }
    })
    readonly property var colors: palettes[theme][dark ? "dark" : "light"]

    readonly property color bgApp: colors.bgApp
    readonly property color bgSidebar: colors.bgSidebar
    readonly property color bgSurface: colors.bgSurface
    readonly property color bgSurfaceHover: colors.bgSurfaceHover
    readonly property color bgSelected: colors.bgSelected
    readonly property color bgInput: colors.bgInput
    readonly property color borderDefault: colors.borderDefault
    readonly property color borderStrong: colors.borderStrong
    readonly property color textPrimary: colors.textPrimary
    readonly property color textSecondary: colors.textSecondary
    readonly property color textTertiary: colors.textTertiary
    readonly property color textOnAccent: colors.textOnAccent
    readonly property color accent: colors.accent
    readonly property color accentHover: colors.accentHover
    readonly property color accentSubtle: colors.accentSubtle
    readonly property color danger: colors.danger
    readonly property color dangerSubtle: colors.dangerSubtle
    readonly property color success: colors.success
    readonly property color successSubtle: colors.successSubtle
    readonly property color warning: colors.warning
    readonly property color warningSubtle: colors.warningSubtle
    readonly property color record: colors.record
    readonly property color scrim: colors.scrim

    // Subject colors are the same in every theme and mode (red, orange, yellow, green, teal,
    // blue, purple, pink).
    readonly property var subjectColors: ["#E03131", "#F76707", "#F59F00", "#2F9E44",
                                          "#0C8599", "#1C7ED6", "#7048E8", "#D6336C"]

    readonly property int spaceXs: 4
    readonly property int spaceSm: 8
    readonly property int spaceMd: 12
    readonly property int spaceLg: 16
    readonly property int spaceXl: 24
    readonly property int space2xl: 32
    readonly property int radiusSm: 6
    readonly property int radiusMd: 10
    readonly property int radiusLg: 14
    readonly property int controlHeight: 36

    readonly property int fontTitle: 22
    readonly property int fontHeading: 16
    readonly property int fontBody: 14
    readonly property int fontCaption: 12

    function icon(name) {
        return Qt.resolvedUrl("../icons/" + name + ".svg")
    }
}
