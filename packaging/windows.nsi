; Installs for one person, so Windows asks for no administrator.
Unicode true
!include MUI2.nsh
Name "Unclash"
OutFile "${OUT}"
InstallDir "$LOCALAPPDATA\Programs\Unclash"
RequestExecutionLevel user
SetCompressor /SOLID lzma
!define MUI_ICON "${SOURCE}/app/unclash.ico"
!define MUI_UNICON "${SOURCE}/app/unclash.ico"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Start Unclash"
!define MUI_FINISHPAGE_RUN_FUNCTION Launch
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${SOURCE}/app/LICENSE"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Unclash"

Function Launch
  SetOutPath "$INSTDIR\app"
  Exec '"$INSTDIR\python\pythonw.exe" -s "$INSTDIR\app\start.pyw"'
FunctionEnd

Section
  ; An older version may leave files that the new one does not have.
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app"
  SetOutPath "$INSTDIR"
  File /r "${SOURCE}/python"
  File /r "${SOURCE}/app"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  SetOutPath "$INSTDIR\app"
  CreateShortcut "$SMPROGRAMS\Unclash.lnk" "$INSTDIR\python\pythonw.exe" '-s "$INSTDIR\app\start.pyw"' "$INSTDIR\app\unclash.ico"
  CreateShortcut "$DESKTOP\Unclash.lnk" "$INSTDIR\python\pythonw.exe" '-s "$INSTDIR\app\start.pyw"' "$INSTDIR\app\unclash.ico"
  WriteRegStr HKCU "${KEY}" "DisplayName" "Unclash"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\app\unclash.ico"
  WriteRegStr HKCU "${KEY}" "Publisher" "Unclash contributors"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
SectionEnd

Section Uninstall
  ; Projects are in %LOCALAPPDATA%\Unclash and stay.
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\app"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\Unclash.lnk"
  Delete "$DESKTOP\Unclash.lnk"
  DeleteRegKey HKCU "${KEY}"
SectionEnd
