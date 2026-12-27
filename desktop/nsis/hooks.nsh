; QuoteX NSIS installer hooks
;
; Runs alongside desktop/nsis/installer.nsi:
;   1. Stops any lingering QuoteXBackend.exe (e.g. an open Legacy Transfer window)
;      via Windows Restart Manager before updating or uninstalling.
;   2. Removes the previous bundled backend before copying new files so updates
;      never leave stale DLLs or hashed frontend assets behind.
;   3. Adds a Start Menu shortcut for "QuoteX Legacy Transfer" pointing to
;      QuoteXBackend.exe legacy-transfer (which uses %LOCALAPPDATA%\QuoteX\data).
;   4. Removes the Legacy Transfer shortcut and the bundled backend on uninstall,
;      while NEVER touching user data in %LOCALAPPDATA%\QuoteX\data.

!macro QUOTEX_STOP_BACKEND
  ${If} ${FileExists} "$INSTDIR\backend\QuoteXBackend.exe"
    !insertmacro CheckIfAppIsRunning "$INSTDIR\backend\QuoteXBackend.exe" "${PRODUCTNAME} Backend"
  ${EndIf}
!macroend

; Deletes only what QuoteX itself puts in the folder. The user can choose any
; install location, so a "backend" folder there may hold somebody else's files.
!macro QUOTEX_REMOVE_BACKEND
  RMDir /r "$INSTDIR\backend\_internal"
  Delete "$INSTDIR\backend\QuoteXBackend.exe"
  RMDir "$INSTDIR\backend"
!macroend

!macro NSIS_HOOK_PREINSTALL
  !insertmacro QUOTEX_STOP_BACKEND
  !insertmacro QUOTEX_REMOVE_BACKEND
!macroend

!macro NSIS_HOOK_POSTINSTALL
  ${If} $NoShortcutMode <> 1
    StrCpy $R9 "$AppStartMenuFolder"
    ${If} $R9 == ""
      StrCpy $R9 "${STARTMENUFOLDER}"
    ${EndIf}
    CreateDirectory "$SMPROGRAMS\$R9"
    CreateShortCut "$SMPROGRAMS\$R9\QuoteX Legacy Transfer.lnk" "$INSTDIR\backend\QuoteXBackend.exe" "legacy-transfer" "$INSTDIR\QuoteX.exe" 0 SW_SHOWMINIMIZED "" "Import data from QuoteX 0.2"
  ${EndIf}
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro QUOTEX_STOP_BACKEND
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  ${If} $UpdateMode <> 1
    StrCpy $R9 "$AppStartMenuFolder"
    ${If} $R9 == ""
      StrCpy $R9 "${STARTMENUFOLDER}"
    ${EndIf}
    Delete "$SMPROGRAMS\$R9\QuoteX Legacy Transfer.lnk"
    RMDir "$SMPROGRAMS\$R9"
    Delete "$SMPROGRAMS\${STARTMENUFOLDER}\QuoteX Legacy Transfer.lnk"
    RMDir "$SMPROGRAMS\${STARTMENUFOLDER}"
  ${EndIf}

  !insertmacro QUOTEX_REMOVE_BACKEND
  RMDir "$INSTDIR"
!macroend
