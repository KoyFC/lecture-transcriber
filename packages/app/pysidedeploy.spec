[app]

# title of your application
title = Lecture Transcriber

# project root directory. default = The parent directory of input_file
project_dir = src/lecture_transcriber_app

# source file entry point path. default = main.py
input_file = /home/jorge/Documentos/GitHub/lecture-transcriber/packages/app/src/lecture_transcriber_app/main.py

# directory where the executable output is generated
exec_directory = ../../dist

# path to the project file relative to project_dir
project_file = 

# application icon
icon = /home/jorge/Documentos/GitHub/lecture-transcriber/.venv/lib/python3.13/site-packages/PySide6/scripts/deploy_lib/pyside_icon.jpg

[python]

# python packages to install
packages = Nuitka==4.4

# buildozer = for deploying Android application
android_packages = buildozer==1.6.0,cython==0.29.33

[qt]

# paths to required qml files. comma separated
# normally all the qml files required by the project are added automatically
# design studio projects include the qml files using qt resources
qml_files = qml/Main.qml,qml/controls/AppButton.qml,qml/controls/AppComboBox.qml,qml/controls/AppDialog.qml,qml/controls/AppMenu.qml,qml/controls/AppMenuItem.qml,qml/controls/AppProgressBar.qml,qml/controls/AppSwitch.qml,qml/controls/AppText.qml,qml/controls/AppTextField.qml,qml/controls/Card.qml,qml/controls/ConfirmDialog.qml,qml/controls/DownloadProgress.qml,qml/controls/FolderMenu.qml,qml/controls/FolderTile.qml,qml/controls/HistoryRow.qml,qml/controls/Icon.qml,qml/controls/NavItem.qml,qml/controls/RecordingDetails.qml,qml/controls/RecordingMenu.qml,qml/controls/SettingRow.qml,qml/controls/StatusBadge.qml,qml/controls/SubjectBox.qml,qml/controls/SubjectDot.qml,qml/controls/WheelScroll.qml,qml/pages/HomePage.qml,qml/pages/LivePage.qml,qml/pages/ModelsPage.qml,qml/pages/QueuePage.qml,qml/pages/RecordingsPage.qml,qml/pages/SettingsPage.qml,qml/pages/SetupWizard.qml,qml/pages/SubjectsPage.qml,qml/pages/TranscriptPage.qml,qml/recording/LevelMeter.qml,qml/recording/LiveTranscript.qml,qml/recording/RecorderBar.qml,qml/recording/RecordingStatus.qml,qml/recording/RecordingClock.qml,qml/theme/Theme.qml

# excluded qml plugin binaries
excluded_qml_plugins = QtCharts,QtQuick3D,QtSensors,QtTest,QtWebEngine,QtConcurrent,QtEglFSDeviceIntegration,QtEglFsKmsSupport,QtLabs,QtLottie,QtPrintSupport,QtQmlDesignSupport,QtQmlLocalStorage,QtQmlXmlListModel,QtQuickEffects,QtQuickParticles,QtQuickShapes,QtQuickTest,QtQuickTimeline,QtQuickVectorImage,QtSql,QtWaylandCompositor

# qt modules used. comma separated
modules = Core,DBus,Gui,Network,OpenGL,Qml,QmlMeta,QmlModels,QmlWorkerScript,Quick,QuickControls2,QuickTemplates2,Svg,Widgets

# qt plugins used by the application. only relevant for desktop deployment
# for qt plugins used in android application see [android][plugins]
plugins = accessiblebridge,egldeviceintegrations,generic,iconengines,imageformats,networkaccess,networkinformation,platforminputcontexts,platforms,platforms/darwin,platformthemes,qmltooling,scenegraph,tls,vectorimageformats,wayland-decoration-client,wayland-graphics-integration-client,wayland-shell-integration,xcbglintegrations

[android]

# path to pyside wheel
wheel_pyside = 

# path to shiboken wheel
wheel_shiboken = 

# plugins to be copied to libs folder of the packaged application. comma separated
plugins = 

[ios]

# path to pyside wheel
wheel_pyside = 

# path to shiboken wheel
wheel_shiboken = 

# path to python.xcframework
xcframework_path = 

# reverse-dns bundle identifier, eg = com.example.myapp
# default (like xcode's own placeholder) = com.example.<app name, alphanumeric only>
bundle_id = 

# apple developer team id, used for code signing. only required for device builds
team_id = 

# app version (cfbundleshortversionstring)
version = 1.0

# minimum ios deployment target. default = read from the PySide6 wheel's embedded
# qt-for-ios kit
deployment_target = 

# path to an .entitlements file, relative to project_dir
entitlements = 

# code signing style. possible values = [Automatic, Manual]
signing_style = Automatic

# extra header search paths, relative to project_dir. comma separated
header_search_paths = 

[nuitka]

# usage description for permissions requested by the app as found in the info.plist file
# of the app bundle. comma separated
# eg = extra_args = --quiet --noinclude-qt-translations --nofollow-import-to=PySide6.QtWidgets --noinclude-dlls=*/qml/QtQuick/Controls/* --noinclude-data-files=*/qml/QtQuick/Controls/* --noinclude-dlls=*/qml/QtQuick/VirtualKeyboard/* --noinclude-data-files=*/qml/QtQuick/VirtualKeyboard/* --noinclude-dlls=*/qml/QtQuick/VectorImage/* --noinclude-data-files=*/qml/QtQuick/VectorImage/* --noinclude-dlls=*/qml/QtQuick/tooling/* --noinclude-data-files=*/qml/QtQuick/tooling/* --noinclude-dlls=*/qml/QtQuick/Timeline/* --noinclude-data-files=*/qml/QtQuick/Timeline/* --noinclude-dlls=*/qml/QtQuick/Templates/* --noinclude-data-files=*/qml/QtQuick/Templates/* --noinclude-dlls=*/qml/QtQuick/Shapes/* --noinclude-data-files=*/qml/QtQuick/Shapes/* --noinclude-dlls=*/qml/QtQuick/Scene3D/* --noinclude-data-files=*/qml/QtQuick/Scene3D/* --noinclude-dlls=*/qml/QtQuick/Scene2D/* --noinclude-data-files=*/qml/QtQuick/Scene2D/* --noinclude-dlls=*/qml/QtQuick/Pdf/* --noinclude-data-files=*/qml/QtQuick/Pdf/* --noinclude-dlls=*/qml/QtQuick/Particles/* --noinclude-data-files=*/qml/QtQuick/Particles/* --noinclude-dlls=*/qml/QtQuick/LocalStorage/* --noinclude-data-files=*/qml/QtQuick/LocalStorage/* --noinclude-dlls=*/qml/QtQuick/Effects/* --noinclude-data-files=*/qml/QtQuick/Effects/* --noinclude-dlls=*/qml/QtQuick/Dialogs/* --noinclude-data-files=*/qml/QtQuick/Dialogs/* --noinclude-dlls=*/qml/QtWayland/* --noinclude-data-files=*/qml/QtWayland/* --noinclude-dlls=*/qml/QtTest/* --noinclude-data-files=*/qml/QtTest/* --noinclude-dlls=*/qt-plugins/platforms/libqeglfs.so --noinclude-dlls=*/qt-plugins/platforms/libqlinuxfb.so --noinclude-dlls=*/qt-plugins/platforms/libqminimalegl.so --noinclude-dlls=*/qt-plugins/platforms/libqminimal.so --noinclude-dlls=*/qt-plugins/platforms/libqvkkhrdisplay.so --noinclude-dlls=*/qt-plugins/platforms/libqvnc.so --noinclude-dlls=*/qt-plugins/egldeviceintegrations/* --noinclude-dlls=*/qt-plugins/qmltooling/* --noinclude-dlls=*/qt-plugins/printsupport/*
macos.permissions = 

# mode of using nuitka. accepts standalone or onefile. default = standalone
# standalone creates a folder with the executable and its dependencies.
# onefile creates a single executable that unpacks itself at every start.
mode = standalone

# specify any extra nuitka arguments
extra_args = --quiet --noinclude-qt-translations --noinclude-dlls=*/qml/QtQuick/Controls/Material/* --noinclude-data-files=*/qml/QtQuick/Controls/Material/* --noinclude-dlls=*/qml/QtQuick/Controls/Universal/* --noinclude-data-files=*/qml/QtQuick/Controls/Universal/* --noinclude-dlls=*/qml/QtQuick/Controls/Fusion/* --noinclude-data-files=*/qml/QtQuick/Controls/Fusion/* --noinclude-dlls=*/qml/QtQuick/Controls/Imagine/* --noinclude-data-files=*/qml/QtQuick/Controls/Imagine/* --noinclude-dlls=*/qml/QtQuick/Controls/FluentWinUI3/* --noinclude-data-files=*/qml/QtQuick/Controls/FluentWinUI3/* --noinclude-dlls=*/qml/QtQuick/Controls/Native/* --noinclude-data-files=*/qml/QtQuick/Controls/Native/* --noinclude-dlls=*/qml/QtQuick/VirtualKeyboard/* --noinclude-data-files=*/qml/QtQuick/VirtualKeyboard/* --noinclude-dlls=*/qml/QtQuick/VectorImage/* --noinclude-data-files=*/qml/QtQuick/VectorImage/* --noinclude-dlls=*/qml/QtQuick/tooling/* --noinclude-data-files=*/qml/QtQuick/tooling/* --noinclude-dlls=*/qml/QtQuick/Timeline/* --noinclude-data-files=*/qml/QtQuick/Timeline/* --noinclude-dlls=*/qml/QtQuick/Shapes/* --noinclude-data-files=*/qml/QtQuick/Shapes/* --noinclude-dlls=*/qml/QtQuick/Scene3D/* --noinclude-data-files=*/qml/QtQuick/Scene3D/* --noinclude-dlls=*/qml/QtQuick/Scene2D/* --noinclude-data-files=*/qml/QtQuick/Scene2D/* --noinclude-dlls=*/qml/QtQuick/Pdf/* --noinclude-data-files=*/qml/QtQuick/Pdf/* --noinclude-dlls=*/qml/QtQuick/Particles/* --noinclude-data-files=*/qml/QtQuick/Particles/* --noinclude-dlls=*/qml/QtQuick/LocalStorage/* --noinclude-data-files=*/qml/QtQuick/LocalStorage/* --noinclude-dlls=*/qml/QtQuick/Effects/* --noinclude-data-files=*/qml/QtQuick/Effects/* --noinclude-dlls=*/qml/QtWayland/* --noinclude-data-files=*/qml/QtWayland/* --noinclude-dlls=*/qml/QtTest/* --noinclude-data-files=*/qml/QtTest/* --noinclude-dlls=*/qt-plugins/platforms/libqeglfs.so --noinclude-dlls=*/qt-plugins/platforms/libqlinuxfb.so --noinclude-dlls=*/qt-plugins/platforms/libqminimalegl.so --noinclude-dlls=*/qt-plugins/platforms/libqminimal.so --noinclude-dlls=*/qt-plugins/platforms/libqvkkhrdisplay.so --noinclude-dlls=*/qt-plugins/platforms/libqvnc.so --noinclude-dlls=*/qt-plugins/egldeviceintegrations/* --noinclude-dlls=*/qt-plugins/qmltooling/* --noinclude-dlls=*/qt-plugins/printsupport/* --include-package-data=lecture_transcriber_core --include-package=av --include-package=sherpa_onnx --include-data-files=qml/theme/qmldir=qml/theme/qmldir --include-data-dir=qml/icons=qml/icons --include-module=keyring.backends.SecretService --include-module=keyring.backends.Windows

[buildozer]

# build mode
# possible values = ["aarch64", "x86_64"]
# release creates a .aab, while debug creates a .apk
mode = debug

# path to pyside6 and shiboken6 recipe dir
recipe_dir = 

# path to extra qt android .jar files to be loaded by the application
jars_dir = 

# if empty, uses default ndk path downloaded by buildozer
ndk_path = 

# if empty, uses default sdk path downloaded by buildozer
sdk_path = 

# other libraries to be loaded at app startup. comma separated.
local_libs = 

# architecture of deployed platform
arch = 

