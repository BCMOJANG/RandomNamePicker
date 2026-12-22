Unicode true
RequestExecutionLevel user
!include "MUI2.nsh"
!include "x64.nsh"

Name "随机点名"
!ifdef EXPORT_UNINSTALLER
OutFile "build/export-uninstaller.exe"
SilentInstall silent
!else
OutFile "release/RandomNamePicker-${ARCH}-setup.exe"
!endif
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
!ifndef EXPORT_UNINSTALLER
Var Choice
Var DesktopChoice
!endif
Var RosterBackup
Var Logo
Var Heading
Var Note
!ifndef EXPORT_UNINSTALLER
Page custom SetupPage SetupLeave
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\随机点名.exe"
!define MUI_FINISHPAGE_RUN_TEXT "打开随机点名"
!define MUI_FINISHPAGE_TITLE "随机点名已安装"
!define MUI_FINISHPAGE_TEXT "点击悬浮球即可点名。右键打开设置，编辑你的名单。"
!insertmacro MUI_PAGE_FINISH
!endif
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

!ifdef EXPORT_UNINSTALLER
; Build the identical uninstall UI without touching the build machine's install.
Section
  WriteUninstaller "$EXEDIR\Uninstall.exe"
  IfErrors 0 +2
  SetErrorLevel 1
SectionEnd
!else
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
!endif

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
  !insertmacro Panel "卸载随机点名" "请先退出随机点名，再继续卸载。"
  ${NSD_CreateLabel} 8u 63u 282u 42u "将删除整个安装目录，包括设置、点名进度、更新缓存及其他文件。$\r$\n$INSTDIR"
  Pop $0
  IfFileExists "$INSTDIR\names.txt" 0 missing
  ${NSD_CreateLabel} 8u 107u 282u 28u "点击卸载后，可选择将名单另存到桌面。"
  Goto showPage
  missing:
  ${NSD_CreateLabel} 8u 107u 282u 28u "没有找到本地名单。"
  showPage:
  Pop $Note
  SetCtlColors $Note 536581 FFFFFF
  nsDialogs::Show
FunctionEnd

Function un.OptionsLeave
  ; Never recursively delete a relocated uninstaller's containing directory.
  GetFullPathName $0 "$LOCALAPPDATA\Programs\RandomNamePicker"
  StrCmp $INSTDIR $0 0 unsafe
  System::Call 'kernel32::GetFileAttributesW(w "$INSTDIR") i.r0'
  IntOp $0 $0 & 0x400
  StrCmp $0 0 0 unsafe

  StrCpy $RosterBackup ""
  IfFileExists "$INSTDIR\names.txt" 0 done
  StrCpy $RosterBackup "$DESKTOP\点名名单.txt"
  StrCpy $1 1
  unique:
    IfFileExists "$RosterBackup" 0 ask
    IntOp $1 $1 + 1
    StrCpy $RosterBackup "$DESKTOP\点名名单 ($1).txt"
    Goto unique
  ask:
  Call un.CheckRoster
  ${If} $0 == 0
    MessageBox MB_YESNOCANCEL|MB_ICONQUESTION|MB_DEFBUTTON2 "是否保留当前的示例名单？$\r$\n$\r$\n是：另存到 $RosterBackup$\r$\n否：随安装目录删除$\r$\n取消：停止卸载" /SD IDNO IDYES save IDNO discard
  ${Else}
    MessageBox MB_YESNOCANCEL|MB_ICONQUESTION|MB_DEFBUTTON1 "是否保留点名名单？$\r$\n$\r$\n是：另存到 $RosterBackup$\r$\n否：永久删除名单$\r$\n取消：停止卸载" /SD IDYES IDYES save IDNO discard
  ${EndIf}
  Abort
  discard:
    StrCpy $RosterBackup ""
    Goto done
  save:
    ; Fail rather than overwrite if another file appeared after the prompt.
    System::Call 'kernel32::CopyFileW(w "$INSTDIR\names.txt", w "$RosterBackup", i 1) i.r0'
    StrCmp $0 0 0 done
    MessageBox MB_OK|MB_ICONSTOP "无法将名单保存到桌面，已停止卸载。请检查桌面权限和可用空间。" /SD IDOK
    Abort
  unsafe:
    MessageBox MB_OK|MB_ICONSTOP "无法确认安装目录，已停止卸载。" /SD IDOK
    Abort
  done:
FunctionEnd

; Remove directory links themselves without following them into other folders.
Function un.RemoveTree
  Exch $0
  Push $1
  Push $2
  Push $3
  FindFirst $1 $2 "$0\*"
  loop:
    StrCmp $2 "" close
    StrCmp $2 "." next
    StrCmp $2 ".." next
    System::Call 'kernel32::GetFileAttributesW(w "$0\$2") i.r3'
    StrCmp $3 -1 next
    IntOp $3 $3 & 0x410
    ${If} $3 == 16
      Push "$0\$2"
      Call un.RemoveTree
    ${ElseIf} $3 == 1040
      RMDir "$0\$2"
    ${Else}
      StrCmp "$0\$2" "$INSTDIR\Uninstall.exe" next
      Delete "$0\$2"
    ${EndIf}
  next:
    FindNext $1 $2
    Goto loop
  close:
  FindClose $1
  StrCmp $0 $INSTDIR +2
  RMDir "$0"
  Pop $3
  Pop $2
  Pop $1
  Pop $0
FunctionEnd

Section "Uninstall"
  ${If} ${Silent}
    Call un.OptionsLeave
  ${EndIf}
  SetOutPath "$TEMP"
  Delete "$INSTDIR\随机点名.exe"
  IfFileExists "$INSTDIR\随机点名.exe" 0 +3
  MessageBox MB_OK "请先退出随机点名再卸载。" /SD IDOK
  Abort
  Push "$INSTDIR"
  Call un.RemoveTree
  FindFirst $0 $1 "$INSTDIR\*"
  check:
    StrCmp $1 "" finish
    StrCmp $1 "." next
    StrCmp $1 ".." next
    StrCmp $1 "Uninstall.exe" next
    FindClose $0
    Goto blocked
  next:
    FindNext $0 $1
    Goto check
  finish:
  FindClose $0
  Delete "$INSTDIR\Uninstall.exe"
  ClearErrors
  RMDir "$INSTDIR"
  IfErrors blocked removed
  blocked:
  MessageBox MB_OK|MB_ICONSTOP "部分文件仍在使用，安装目录未完全删除。请关闭占用文件的程序后重试。" /SD IDOK
  Abort
  removed:
  ReadRegStr $0 HKCU "${RUN}" "RandomNameCaller"
  StrCmp $0 '"$INSTDIR\随机点名.exe" --autostart' 0 +2
  DeleteRegValue HKCU "${RUN}" "RandomNameCaller"
  ReadRegStr $0 HKCU "${UNINSTALL}" "DesktopShortcut"
  StrCmp $0 "$DESKTOP\随机点名.lnk" 0 +2
  Delete "$DESKTOP\随机点名.lnk"
  DeleteRegKey HKCU "${UNINSTALL}"
  Delete "$SMPROGRAMS\随机点名.lnk"
SectionEnd
