; robot-sim.nsi (Claude 2026-12-27): the Windows setup program. Built by installer/build.py with makensis (NSIS 3), also on Linux.
; makensis -DVERSION=x.y.z -DSTAGE=folder with the files to install -DOUT=setup.exe -DPAGES=components.nsh (written by build.py from setup/install.py)
; No administrator rights, no PowerShell, no batch files. Everything goes into one folder; downloads are done by setup/install.py in its own window.
Unicode true
Target amd64-unicode
SetCompressor /SOLID lzma
SetCompressorDictSize 64
!include MUI2.nsh
!include LogicLib.nsh
!include FileFunc.nsh
!include x64.nsh
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\robot-sim"
Name "robot-sim ${VERSION}"
OutFile "${OUT}"
InstallDir "C:\robot-sim"
InstallDirRegKey HKCU "Software\robot-sim" "Folder"
RequestExecutionLevel user
BrandingText "robot-sim ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey ProductName "robot-sim"
VIAddVersionKey FileDescription "robot-sim setup"
VIAddVersionKey FileVersion "${VERSION}"
VIAddVersionKey LegalCopyright "MIT License"

!define MUI_ICON "${STAGE}\classic-renderer\robot-sim.ico"
!define MUI_UNICON "${STAGE}\classic-renderer\robot-sim.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "side.bmp"
!define MUI_ABORTWARNING
!define MUI_COMPONENTSPAGE_SMALLDESC
!define MUI_WELCOMEPAGE_TEXT "This installs robot-sim: a robot arm in a simulator, controlled by an AI model that runs on your graphics card (Direct3D 12).$\r$\n$\r$\nYou choose the simulators, the robot models and the folder. They are downloaded from the internet while installing, so this can take from a few minutes to over an hour.$\r$\n$\r$\nNo administrator rights are needed."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${STAGE}\LICENSE"
!define MUI_PAGE_CUSTOMFUNCTION_SHOW ListTop
!insertmacro MUI_PAGE_COMPONENTS
!define MUI_DIRECTORYPAGE_TEXT_TOP "Choose the disk and the folder. A short path without special characters works best, for example D:\robot-sim. The space includes the packages you ticked."
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE CheckFolder
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION Launch
!define MUI_FINISHPAGE_RUN_TEXT "Start robot-sim"
!define MUI_FINISHPAGE_LINK "Help and news: github.com/koza-coder/robot-sim"
!define MUI_FINISHPAGE_LINK_LOCATION "https://github.com/koza-coder/robot-sim"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Var Packages

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "robot-sim needs 64-bit Windows 10 or 11." /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

; the open groups leave the list scrolled down: a posted WM_VSCROLL / SB_TOP arrives after the page is ready
Function ListTop
  System::Call "user32::PostMessage(p $mui.ComponentsPage.Components, i 0x115, p 6, p 0)"
FunctionEnd

Function Launch
  SetOutPath "$INSTDIR"
  Exec '"$INSTDIR\app\.venv\Scripts\pythonw.exe" "$INSTDIR\classic-renderer\launcher.pyw"'
FunctionEnd

; the uninstaller removes robot-sim's own subfolders, so the folder must be new, empty or an earlier robot-sim
Function CheckFolder
  StrLen $0 $INSTDIR
  ${If} $0 > 60
    MessageBox MB_ICONEXCLAMATION "This path is too long for some of the packages (60 characters at most). Please choose a shorter one, for example D:\robot-sim."
    Abort
  ${EndIf}
  ${If} $0 < 4
    MessageBox MB_ICONEXCLAMATION "Please choose a folder, not a whole disk, for example $INSTDIR\robot-sim."
    Abort
  ${EndIf}
  ${If} ${FileExists} "$INSTDIR\classic-renderer\launcher.pyw"
  ${OrIf} ${FileExists} "$INSTDIR\robot-sim-models-and-videos.txt"
    Return
  ${EndIf}
  ${DirState} "$INSTDIR" $0
  ${If} $0 = 1
    MessageBox MB_ICONEXCLAMATION "This folder already has other files in it. Please choose a new or empty folder."
    Abort
  ${EndIf}
FunctionEnd

Section "robot-sim (required)" SecMain
  SectionIn RO
  SetDetailsPrint both
  AddSize 150000
  SetOutPath "$INSTDIR"
  File /r "${STAGE}\*.*"
  Delete "$INSTDIR\robot-sim-models-and-videos.txt"
  ; files of the zip versions up to 0.9.0
  Delete "$INSTDIR\run-*.bat"
  Delete "$INSTDIR\setup-*.bat"
  Delete "$INSTDIR\classic-renderer\run-*.ps1"
  Delete "$INSTDIR\setup\setup-*.ps1"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "Software\robot-sim" "Folder" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "DisplayName" "robot-sim"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${KEY}" "Publisher" "koza-coder"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\classic-renderer\robot-sim.ico"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "URLInfoAbout" "https://github.com/koza-coder/robot-sim"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  ; Python for the launcher and the download window, inside the folder: no PATH, no registry entry
  System::Call 'kernel32::SetEnvironmentVariable(t "UV_CACHE_DIR", t "$INSTDIR\uv-cache")'
  System::Call 'kernel32::SetEnvironmentVariable(t "UV_PYTHON_INSTALL_DIR", t "$INSTDIR\python")'
  System::Call 'kernel32::SetEnvironmentVariable(t "UV_PYTHON_INSTALL_BIN", t "0")'
  System::Call 'kernel32::SetEnvironmentVariable(t "UV_PYTHON_INSTALL_REGISTRY", t "0")'
  System::Call 'kernel32::SetEnvironmentVariable(t "UV_PYTHON_PREFERENCE", t "only-managed")'
  System::Call 'kernel32::SetEnvironmentVariable(t "UV_NO_PROGRESS", t "1")'
  python:
  ${IfNot} ${FileExists} "$INSTDIR\app\.venv\Scripts\pythonw.exe"
    DetailPrint "Downloading Python (about 25 MB) ..."
    nsExec::ExecToLog '"$INSTDIR\tools\uv.exe" venv "$INSTDIR\app\.venv" --python 3.12'
    Pop $0
    ${If} $0 != 0
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Python could not be downloaded. Please check the internet connection." /SD IDCANCEL IDRETRY python
      SetErrorLevel 2
      Abort "Python could not be downloaded."
    ${EndIf}
  ${EndIf}
SectionEnd

!include "${PAGES}"

SectionGroup "Shortcuts"
  Section "Start menu" SecMenu
    CreateDirectory "$SMPROGRAMS\robot-sim"
    SetOutPath "$INSTDIR"
    CreateShortcut "$SMPROGRAMS\robot-sim\robot-sim.lnk" "$INSTDIR\app\.venv\Scripts\pythonw.exe" '"$INSTDIR\classic-renderer\launcher.pyw"' "$INSTDIR\classic-renderer\robot-sim.ico"
    CreateShortcut "$SMPROGRAMS\robot-sim\Add packages.lnk" "$INSTDIR\app\.venv\Scripts\pythonw.exe" '"$INSTDIR\setup\install.py" --window' "$INSTDIR\classic-renderer\robot-sim.ico"
    CreateShortcut "$SMPROGRAMS\robot-sim\Uninstall robot-sim.lnk" "$INSTDIR\uninstall.exe"
  SectionEnd
  Section "Desktop" SecDesktop
    SetOutPath "$INSTDIR"
    CreateShortcut "$DESKTOP\robot-sim.lnk" "$INSTDIR\app\.venv\Scripts\pythonw.exe" '"$INSTDIR\classic-renderer\launcher.pyw"' "$INSTDIR\classic-renderer\robot-sim.ico"
  SectionEnd
SectionGroupEnd

Section "-packages"
  ${If} $Packages != ""
    DetailPrint "Downloading and installing the packages in their own window ..."
    ${If} ${Silent}
      nsExec::ExecToLog '"$INSTDIR\app\.venv\Scripts\python.exe" "$INSTDIR\setup\install.py"$Packages'
      Pop $0
    ${Else}
      HideWindow
      ExecWait '"$INSTDIR\app\.venv\Scripts\pythonw.exe" "$INSTDIR\setup\install.py"$Packages --window' $0
      BringToFront
    ${EndIf}
    ${If} $0 != 0
      DetailPrint "Not all packages were installed (code $0). Logs: $INSTDIR\logs"
      SetErrorLevel 1
      MessageBox MB_ICONINFORMATION "Not all packages were installed. robot-sim itself is ready: $\"Add packages$\" in its window continues where this stopped." /SD IDOK
    ${EndIf}
  ${EndIf}
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMain} "The launcher window, the robot model server for Direct3D 12 and Python."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMenu} "Entries in the Start menu: robot-sim, Add packages, Uninstall."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "An icon on the desktop."
  !insertmacro DESCRIPTIONS
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Function un.onInit
  ${IfNot} ${FileExists} "$INSTDIR\classic-renderer\launcher.pyw"
    MessageBox MB_ICONSTOP "robot-sim was not found in $INSTDIR." /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

; only what robot-sim itself put there; other files in the folder stay
Section "Uninstall"
  SetOutPath "$TEMP"
  !insertmacro UNFILES
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\uv-cache"
  RMDir /r "$INSTDIR\tools"
  RMDir /r "$INSTDIR\.venv"
  RMDir /r "$INSTDIR\LIBERO"
  RMDir /r "$INSTDIR\LIBERO-PRO"
  RMDir /r "$INSTDIR\vla-eval"
  RMDir /r "$INSTDIR\src-tmp"
  RMDir /r "$INSTDIR\libero-config"
  RMDir /r "$INSTDIR\libero-pro-config"
  RMDir /r "$INSTDIR\logs"
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also delete the downloaded robot models and your videos (folders models and outputs)?" /SD IDNO IDNO keep
    RMDir /r "$INSTDIR\models"
    RMDir /r "$INSTDIR\outputs"
  keep:
  ${If} ${FileExists} "$INSTDIR\models\*.*"
  ${OrIf} ${FileExists} "$INSTDIR\outputs\*.*"
    FileOpen $0 "$INSTDIR\robot-sim-models-and-videos.txt" w  ; lets the setup program use this folder again
    FileWrite $0 "robot-sim was uninstalled; its models and videos were kept here. Installing it into this folder again uses them.$\r$\n"
    FileClose $0
  ${EndIf}
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\robot-sim.lnk"
  RMDir /r "$SMPROGRAMS\robot-sim"
  DeleteRegKey HKCU "${KEY}"
  DeleteRegKey HKCU "Software\robot-sim"
SectionEnd
