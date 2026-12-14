; OfferSeer installer for Windows. Per-user install: no administrator rights needed.
;
; Build (CI does this):
;   makensis /DSRC=<folder with OfferSeer.exe and core\> /DVERSION=0.1.0 /DOUTFILE=<path.exe> installer.nsi
;
; Installs to %LOCALAPPDATA%\Programs\OfferSeer. Your data (%LOCALAPPDATA%\OfferSeer) is separate and is
; never touched by installing, upgrading or uninstalling.
; Needs the Microsoft Edge WebView2 runtime, which ships with Windows 11.

Unicode true
!include "MUI2.nsh"

!define APPNAME "OfferSeer"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APPNAME}"
!ifndef VERSION
  !define VERSION "0.1.0"
!endif
!ifndef SRC
  !error "Pass /DSRC=<folder containing OfferSeer.exe and core\>"
!endif
!ifndef OUTFILE
  !define OUTFILE "OfferSeer-${VERSION}-setup.exe"
!endif

Name "${APPNAME}"
OutFile "${OUTFILE}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\${APPNAME}"
SetCompressor /SOLID lzma

!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\OfferSeer.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open OfferSeer"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Section "Install"
  SetOutPath "$INSTDIR"
  ; Remove the previous version's packaged core so no stale files are left behind.
  RMDir /r "$INSTDIR\core"
  File "${SRC}\OfferSeer.exe"
  File /r "${SRC}\core"
  WriteUninstaller "$INSTDIR\uninstall.exe"

  CreateShortcut "$SMPROGRAMS\${APPNAME}.lnk" "$INSTDIR\OfferSeer.exe"

  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\OfferSeer.exe"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  ; Program files only. Your data in %LOCALAPPDATA%\OfferSeer stays.
  Delete "$INSTDIR\OfferSeer.exe"
  Delete "$INSTDIR\uninstall.exe"
  RMDir /r "$INSTDIR\core"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
SectionEnd
