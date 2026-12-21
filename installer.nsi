Unicode true
RequestExecutionLevel user
!include "MUI2.nsh"
!include "x64.nsh"

Name "随机点名"
OutFile "release/RandomNamePicker-${ARCH}-setup.exe"
InstallDir "$LOCALAPPDATA\Programs\RandomNamePicker"
!define RUN "Software\Microsoft\Windows\CurrentVersion\Run"
!define UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\RandomNamePicker"
!define MUI_ICON "picker.ico"
!define MUI_UNICON "picker.ico"
!define MUI_COMPONENTSPAGE_NODESC
!define MUI_PAGE_HEADER_TEXT "安装随机点名"
!define MUI_PAGE_HEADER_SUBTEXT "仅为当前用户安装。"
!define MUI_COMPONENTSPAGE_TEXT_TOP "安装到 $INSTDIR。安装前请退出正在运行的随机点名。"
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\随机点名.exe"
!define MUI_FINISHPAGE_RUN_TEXT "打开随机点名"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

Section "随机点名" main
  SectionIn RO
  SetOutPath "$INSTDIR"
  File /oname=随机点名.exe "payload-${ARCH}/随机点名_onedir.exe"
  File /r "payload-${ARCH}/_internal"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\随机点名.lnk" "$INSTDIR\随机点名.exe"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayName" "随机点名"
  WriteRegStr HKCU "${UNINSTALL}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINSTALL}" "DisplayIcon" "$INSTDIR\随机点名.exe"
  ReadRegStr $0 HKCU "${RUN}" "RandomNameCaller"
  StrCmp $0 '"$INSTDIR\随机点名.exe" --autostart' 0 +2
  DeleteRegValue HKCU "${RUN}" "RandomNameCaller"
SectionEnd

Section "开机自启动" startup
  WriteRegStr HKCU "${RUN}" "RandomNameCaller" '"$INSTDIR\随机点名.exe" --autostart'
SectionEnd

Function .onInit
!if "${ARCH}" == "x64"
  ${IfNot} ${RunningX64}
    MessageBox MB_OK "请下载 32 位安装程序。"
    Abort
  ${EndIf}
!endif
  IfFileExists "$INSTDIR\随机点名.exe" 0 done
  ReadRegStr $0 HKCU "${RUN}" "RandomNameCaller"
  StrCmp $0 '"$INSTDIR\随机点名.exe" --autostart' done
  SectionSetFlags ${startup} 0
  done:
FunctionEnd

Section "Uninstall"
  Delete "$INSTDIR\随机点名.exe"
  IfFileExists "$INSTDIR\随机点名.exe" 0 +3
  MessageBox MB_OK "请先退出随机点名再卸载。"
  Abort
  ReadRegStr $0 HKCU "${RUN}" "RandomNameCaller"
  StrCmp $0 '"$INSTDIR\随机点名.exe" --autostart' 0 +2
  DeleteRegValue HKCU "${RUN}" "RandomNameCaller"
  DeleteRegKey HKCU "${UNINSTALL}"
  Delete "$SMPROGRAMS\随机点名.lnk"
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\Uninstall.exe"
  Delete "$INSTDIR\.picker-check"
  RMDir "$INSTDIR"
SectionEnd
