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
!include "nsDialogs.nsh"
!include "Sections.nsh"
!define MUI_FONT "Microsoft YaHei UI"
!define MUI_FONTSIZE 9
!define MUI_BGCOLOR FFFFFF
!define MUI_TEXTCOLOR 172744
!define MUI_HEADER_TRANSPARENT_TEXT
BrandingText " "
ShowInstDetails nevershow
ShowUninstDetails nevershow
Var Choice
Var DesktopChoice
Var RemoveRoster
Var Logo
Var Heading
Var Note
Page custom SetupPage SetupLeave
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\随机点名.exe"
!define MUI_FINISHPAGE_RUN_TEXT "打开随机点名"
!define MUI_FINISHPAGE_TITLE "随机点名已安装"
!define MUI_FINISHPAGE_TEXT "点击悬浮球即可点名。右键打开设置，编辑你的名单。"
!insertmacro MUI_PAGE_FINISH
UninstPage custom un.Options un.OptionsLeave
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"

!macro Panel title subtitle
  !insertmacro MUI_HEADER_TEXT "${title}" "${subtitle}"
  nsDialogs::Create 1018
  Pop $0
  SetCtlColors $0 172744 FFFFFF
  ${NSD_CreateIcon} 8u 9u 24u 24u ""
  Pop $0
  ${NSD_SetIconFromInstaller} $0 $Logo
  ${NSD_CreateLabel} 40u 9u 246u 22u "随机点名"
  Pop $0
  CreateFont $Heading "Microsoft YaHei UI" 15 700
  SendMessage $0 ${WM_SETFONT} $Heading 1
  SetCtlColors $0 1859CE FFFFFF
  ${NSD_CreateLabel} 40u 33u 248u 16u "${ARCH}   /   仅当前用户"
  Pop $0
  SetCtlColors $0 536581 FFFFFF
  ${NSD_CreateLabel} 8u 53u 282u 1u ""
  Pop $0
  SetCtlColors $0 2563EB 2563EB
  GetDlgItem $0 $HWNDPARENT 1
  SetCtlColors $0 FFFFFF 2563EB
!macroend

Section "随机点名" main
  SectionIn RO
  SetOutPath "$INSTDIR"
  File /oname=随机点名.exe "payload-${ARCH}\*_onedir.exe"
  File /r "payload-${ARCH}\_internal"
  File "picker.ico"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\随机点名.lnk" "$INSTDIR\随机点名.exe"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayName" "随机点名"
  WriteRegStr HKCU "${UNINSTALL}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINSTALL}" "DisplayIcon" '"$INSTDIR\picker.ico",0'
  ReadRegStr $0 HKCU "${RUN}" "RandomNameCaller"
  StrCmp $0 '"$INSTDIR\随机点名.exe" --autostart' 0 +2
  DeleteRegValue HKCU "${RUN}" "RandomNameCaller"
SectionEnd

Section "开机自启动" startup
  WriteRegStr HKCU "${RUN}" "RandomNameCaller" '"$INSTDIR\随机点名.exe" --autostart'
SectionEnd

Section /o "创建桌面快捷方式" desktopShortcut
  IfFileExists "$DESKTOP\随机点名.lnk" done
  ClearErrors
  CreateShortcut "$DESKTOP\随机点名.lnk" "$INSTDIR\随机点名.exe"
  IfErrors done
  WriteRegStr HKCU "${UNINSTALL}" "DesktopShortcut" "$DESKTOP\随机点名.lnk"
  done:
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

Function SetupPage
  !insertmacro Panel "安装随机点名" "安装前请退出正在运行的随机点名。"
  ${NSD_CreateLabel} 8u 63u 280u 14u "安装位置"
  Pop $0
  ${NSD_CreateLabel} 8u 79u 282u 27u "$INSTDIR"
  Pop $0
  SetCtlColors $0 536581 FFFFFF
  ${NSD_CreateCheckbox} 8u 109u 146u 18u "登录 Windows 时自动启动"
  Pop $Choice
  ${If} ${SectionIsSelected} ${startup}
    ${NSD_Check} $Choice
  ${EndIf}
  ${NSD_CreateCheckbox} 160u 109u 130u 18u "创建桌面快捷方式"
  Pop $DesktopChoice
  ${If} ${SectionIsSelected} ${desktopShortcut}
    ${NSD_Check} $DesktopChoice
  ${EndIf}
  nsDialogs::Show
FunctionEnd

Function SetupLeave
  ${NSD_GetState} $Choice $0
  SectionSetFlags ${startup} $0
  ${NSD_GetState} $DesktopChoice $0
  SectionSetFlags ${desktopShortcut} $0
FunctionEnd

Function un.CheckRoster
  StrCpy $0 1
  IfFileExists "$INSTDIR\names.txt" 0 done
  ClearErrors
  ExecWait '"$INSTDIR\随机点名.exe" --check-sample-roster' $0
  IfErrors 0 done
  StrCpy $0 1
  done:
FunctionEnd

Function un.Options
  !insertmacro Panel "卸载随机点名" "卸载会清除设置和点名进度。请先退出程序。"
  StrCpy $Choice ""
  StrCpy $RemoveRoster 0
  IfFileExists "$INSTDIR\names.txt" 0 missing
  Call un.CheckRoster
  ${If} $0 == 0
    ${NSD_CreateLabel} 8u 67u 280u 32u "当前使用的是初始示例名单，将随程序一起删除。"
    Pop $0
  ${Else}
    ${NSD_CreateCheckbox} 8u 65u 280u 18u "保留我的点名名单"
    Pop $Choice
    ${NSD_Check} $Choice
    ${NSD_CreateLabel} 8u 88u 282u 44u "取消勾选将永久删除名单。$\r$\n$INSTDIR\names.txt"
    Pop $Note
    SetCtlColors $Note 536581 FFFFFF
  ${EndIf}
  Goto showPage
  missing:
  ${NSD_CreateLabel} 8u 67u 280u 32u "没有找到本地名单。"
  Pop $0
  showPage:
  nsDialogs::Show
FunctionEnd

Function un.OptionsLeave
  ${If} $Choice != ""
    ${NSD_GetState} $Choice $0
    ${If} $0 == ${BST_UNCHECKED}
      StrCpy $RemoveRoster 1
    ${EndIf}
  ${EndIf}
FunctionEnd

Section "Uninstall"
  ; 删除前复查，避免误删确认页打开后才修改的示例名单。
  Call un.CheckRoster
  StrCmp $0 0 0 +2
  StrCpy $RemoveRoster 1
  Delete "$INSTDIR\随机点名.exe"
  IfFileExists "$INSTDIR\随机点名.exe" 0 +3
  MessageBox MB_OK "请先退出随机点名再卸载。" /SD IDOK
  Abort
  StrCmp $RemoveRoster 1 0 +2
  Delete "$INSTDIR\names.txt"
  Delete "$INSTDIR\progress.json"
  Delete "$INSTDIR\config.json"
  Delete "$INSTDIR\picker.ico"
  ReadRegStr $0 HKCU "${RUN}" "RandomNameCaller"
  StrCmp $0 '"$INSTDIR\随机点名.exe" --autostart' 0 +2
  DeleteRegValue HKCU "${RUN}" "RandomNameCaller"
  ReadRegStr $0 HKCU "${UNINSTALL}" "DesktopShortcut"
  StrCmp $0 "$DESKTOP\随机点名.lnk" 0 +2
  Delete "$DESKTOP\随机点名.lnk"
  DeleteRegKey HKCU "${UNINSTALL}"
  Delete "$SMPROGRAMS\随机点名.lnk"
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\Uninstall.exe"
  Delete "$INSTDIR\.picker-check"
  RMDir "$INSTDIR"
SectionEnd
