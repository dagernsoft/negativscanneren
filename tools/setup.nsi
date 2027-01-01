Unicode true
!include MUI2.nsh
!include x64.nsh
!include WinVer.nsh
Name "Negativscanneren"
OutFile "/tmp/build/v22/Negativscanneren-installer.exe"
InstallDir "$LOCALAPPDATA\Programs\Negativscanneren"
RequestExecutionLevel user
SetCompressor /SOLID lzma
!define MUI_ICON "/tmp/build/stage22/versions/2.2/icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\python\pythonw.exe"
!define MUI_FINISHPAGE_RUN_PARAMETERS '-s -E $\"$INSTDIR\start.py$\"'
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Norwegian"
!define UN "Software\Microsoft\Windows\CurrentVersion\Uninstall\Negativscanneren"
Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "Negativscanneren krever 64-bits Windows 10 eller 11." /SD IDOK
    Abort
  ${EndIf}
FunctionEnd
Section
  SetOutPath "$INSTDIR"
  File /r "/tmp/build/stage22/*"
  ; Installing by hand gives this version a fresh start, also if it was marked as not working.
  Delete "$INSTDIR\versions\2.2\bad"
  Delete "$INSTDIR\versions\2.2\tries"
  SetOutPath "$INSTDIR"
  CreateShortcut "$DESKTOP\Negativscanneren.lnk" "$INSTDIR\python\pythonw.exe" '-s -E "$INSTDIR\start.py"' "$INSTDIR\versions\2.2\icon.ico"
  CreateDirectory "$SMPROGRAMS\Negativscanneren"
  CreateShortcut "$SMPROGRAMS\Negativscanneren\Negativscanneren.lnk" "$INSTDIR\python\pythonw.exe" '-s -E "$INSTDIR\start.py"' "$INSTDIR\versions\2.2\icon.ico"
  CreateShortcut "$SMPROGRAMS\Negativscanneren\Les meg.lnk" "$INSTDIR\Les meg.txt"
  WriteUninstaller "$INSTDIR\Avinstaller.exe"
  WriteRegStr HKCU "${UN}" "DisplayName" "Negativscanneren"
  WriteRegStr HKCU "${UN}" "DisplayVersion" "2.2"
  WriteRegStr HKCU "${UN}" "DisplayIcon" "$INSTDIR\versions\2.2\icon.ico"
  WriteRegStr HKCU "${UN}" "UninstallString" '"$INSTDIR\Avinstaller.exe"'
SectionEnd
Section "Uninstall"
  ; Removes only this program's own folders, and only if this really is its
  ; install folder. The scanned pictures are kept.
  IfFileExists "$INSTDIR\start.py" 0 done
  RMDir /r "$INSTDIR\versions"
  RMDir /r "$INSTDIR\app"     ; from before version 2.2
  Delete "$INSTDIR\start.py"
  RMDir /r "$INSTDIR\python"
  Delete "$INSTDIR\Les meg.txt"
  Delete "$INSTDIR\Avinstaller.exe"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\Negativscanneren.lnk"
  Delete "$SMPROGRAMS\Negativscanneren\Negativscanneren.lnk"
  Delete "$SMPROGRAMS\Negativscanneren\Les meg.lnk"
  RMDir "$SMPROGRAMS\Negativscanneren"
  DeleteRegKey HKCU "${UN}"
  done:
SectionEnd
