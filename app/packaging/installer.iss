; Установщик «Сказал» (Inno Setup 7), после PyInstaller (packaging/skazal.spec):
;   ISCC.exe /DAppVersion=1.0.0 /DDistDir=<папка PyInstaller Skazal> /DModelsDir=<папка моделей> /DOutDir=<куда> installer.iss
; Без прав администратора (ни одного UAC), в %LOCALAPPDATA%\Programs\Skazal, модель внутри.
; Данные пользователя (%APPDATA%\Skazal: настройки, словарь) установщик не трогает — при обновлении они целы.
; Выходной файл ВСЕГДА Skazal-Setup.exe, версия — в свойствах файла.

#ifndef AppVersion
  #error Передайте /DAppVersion=X.Y.Z
#endif
#ifndef DistDir
  #error Передайте /DDistDir=<папка сборки PyInstaller>
#endif
#ifndef ModelsDir
  #error Передайте /DModelsDir=<папка моделей>
#endif
#ifndef OutDir
  #define OutDir "out"
#endif

#define MainModel "sherpa-onnx-nemo-transducer-punct-giga-am-v4-ru-en-2026-11-28"
; лёгкая модель прошлых сборок (CC BY 4.0) больше не ставится — при обновлении её папку убираем
#define OldLightModel "sherpa-onnx-nemo-fast-conformer-transducer-be-de-en-es-fr-hr-it-pl-ru-uk-20k-int8"

[Setup]
AppId={{6F0C2B7E-5A1D-4C55-9C3E-5B2A7D1E4F21}
AppName=Сказал
AppVersion={#AppVersion}
AppVerName=Сказал {#AppVersion}
AppPublisher=Сказал
AppPublisherURL=https://shmudivel1-hue.github.io/skazal/
DefaultDirName={localappdata}\Programs\Skazal
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir={#OutDir}
OutputBaseFilename=Skazal-Setup
SetupIconFile=..\data\icon\skazal.ico
LicenseFile=..\LICENSE
UninstallDisplayIcon={app}\Skazal.exe
UninstallDisplayName=Сказал
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=no
RestartApplications=no
ShowLanguageDialog=no
VersionInfoVersion={#AppVersion}
VersionInfoProductName=Сказал
VersionInfoProductVersion={#AppVersion}
VersionInfoProductTextVersion={#AppVersion}
VersionInfoDescription=Установка «Сказал» {#AppVersion}
VersionInfoCompany=Сказал

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[InstallDelete]
; старые файлы программы прошлой версии (модели и данные пользователя не здесь)
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\models\{#OldLightModel}"

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#ModelsDir}\silero_vad.onnx"; DestDir: "{app}\models"; Flags: ignoreversion
Source: "{#ModelsDir}\{#MainModel}\encoder.int8.onnx"; DestDir: "{app}\models\{#MainModel}"; Flags: ignoreversion
Source: "{#ModelsDir}\{#MainModel}\decoder.onnx"; DestDir: "{app}\models\{#MainModel}"; Flags: ignoreversion
Source: "{#ModelsDir}\{#MainModel}\joiner.onnx"; DestDir: "{app}\models\{#MainModel}"; Flags: ignoreversion
Source: "{#ModelsDir}\{#MainModel}\tokens.txt"; DestDir: "{app}\models\{#MainModel}"; Flags: ignoreversion
Source: "{#ModelsDir}\{#MainModel}\LICENSE"; DestDir: "{app}\models\{#MainModel}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Сказал"; Filename: "{app}\Skazal.exe"
Name: "{autoprograms}\Удалить Сказал"; Filename: "{uninstallexe}"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Skazal"; \
  ValueData: """{app}\Skazal.exe"""; Flags: uninsdeletevalue

[Run]
; и после обычной установки (галочка), и после тихой (обновление из программы) — программа стартует снова
Filename: "{app}\Skazal.exe"; Description: "Запустить «Сказал»"; Flags: nowait postinstall

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
; папка загрузки обновлений (в ней только наши установщики)
Type: filesandordirs; Name: "{%TEMP}\Skazal-update"
; кэш comtypes программы (чтение поля для обучения на исправлениях)
Type: filesandordirs; Name: "{%TEMP}\comtypes_cache\Skazal-*"

[Code]
const
  AppMutex = 'Skazal.SingleInstance';

{ Закрыть запущенный Skazal.exe этого пользователя (без админа) и дождаться, пока мьютекс освободится. }
procedure CloseRunningSkazal();
var
  ResultCode, Waited: Integer;
begin
  if not CheckForMutexes(AppMutex) then
    Exit;
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Skazal.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Waited := 0;
  while CheckForMutexes(AppMutex) and (Waited < 10000) do
  begin
    Sleep(250);
    Waited := Waited + 250;
  end;
  Sleep(300);  { файлы exe/dll отпускаются чуть позже мьютекса }
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  CloseRunningSkazal();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  CloseRunningSkazal();
  Result := True;
end;
