import QtQuick
import QtQuick.Controls.Basic
import "../theme"

ComboBox {
    id: box

    implicitHeight: Theme.controlHeight
    leftPadding: Theme.spaceMd
    rightPadding: 2 * Theme.spaceMd + 16
    font.pixelSize: Theme.fontBody
    property int textAlignment: Text.AlignLeft

    // As wide as the option chosen; the list is as wide as the widest one.
    implicitWidth: leftPadding + Math.ceil(metrics.advanceWidth(displayText)) + rightPadding
    readonly property real widestOption: {
        const options = box.model  // measured again whenever the options change
        let widest = 0
        for (let i = 0; i < count; ++i)
            widest = Math.max(widest, metrics.advanceWidth(textAt(i)))
        return Math.ceil(widest)
    }

    FontMetrics {
        id: metrics
        font: box.font
    }

    contentItem: AppText {
        text: box.displayText
        elide: Text.ElideRight
        horizontalAlignment: box.textAlignment
        verticalAlignment: Text.AlignVCenter
    }

    indicator: Icon {
        x: box.width - width - Theme.spaceMd
        y: (box.height - height) / 2
        glyph: "chevron-down"
        size: 16
    }

    background: Rectangle {
        radius: Theme.radiusMd
        color: Theme.bgInput
        border.width: 1
        border.color: box.activeFocus || box.popup.visible ? Theme.accent : Theme.borderStrong
    }

    delegate: ItemDelegate {
        id: option
        required property var modelData
        required property int index

        width: ListView.view.width
        implicitHeight: Theme.controlHeight
        highlighted: box.highlightedIndex === index
        leftPadding: Theme.spaceMd
        rightPadding: Theme.spaceMd
        text: box.textAt(index)

        background: Rectangle {
            radius: Theme.radiusSm
            color: option.highlighted ? Theme.bgSurfaceHover : "transparent"
        }
        contentItem: AppText {
            text: option.text
            elide: Text.ElideRight
            horizontalAlignment: box.textAlignment
            verticalAlignment: Text.AlignVCenter
            color: box.currentIndex === option.index ? Theme.accent : Theme.textPrimary
        }
    }

    // As wide as the widest option even when the box is narrower, growing towards the left.
    popup: Popup {
        x: box.width - width
        y: box.height + Theme.spaceXs
        width: Math.max(box.width, box.leftPadding + box.widestOption + box.rightPadding)
        implicitHeight: Math.min(contentItem.implicitHeight + 2 * padding, 320)
        padding: Theme.spaceXs

        contentItem: ListView {
            id: options
            clip: true
            implicitHeight: contentHeight
            model: box.popup.visible ? box.delegateModel : null
            currentIndex: box.highlightedIndex
            ScrollIndicator.vertical: ScrollIndicator {}

            WheelScroll { view: options }
        }

        background: Rectangle {
            radius: Theme.radiusMd
            color: Theme.bgApp
            border.color: Theme.borderDefault
        }
    }
}
