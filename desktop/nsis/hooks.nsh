; QuoteX NSIS installer hooks
;
; Runs alongside desktop/nsis/installer.nsi:
;   1. Stops any lingering QuoteXBackend.exe via Windows Restart Manager before
;      updating or uninstalling.
;   2. Removes the previous bundled backend before copying new files so updates
;      never leave stale DLLs or hashed frontend assets behind.
;   3. Removes the bundled backend on uninstall, while NEVER touching user data
;      in %LOCALAPPDATA%\QuoteX\data.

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

!macro NSIS_HOOK_PREUNINSTALL
  !insertmacro QUOTEX_STOP_BACKEND
!macroend

!macro NSIS_HOOK_POSTUNINSTALL
  !insertmacro QUOTEX_REMOVE_BACKEND
  RMDir "$INSTDIR"
!macroend
