# OpenArm テレオペ収録（Apptainer）

この文書では、`openarm_teleop`でbilateral controlを動かし、doraでUDP telemetryと
カメラ画像を収録する推奨手順だけを説明します。通常は次の一括起動スクリプトを使用します。

```text
apptainer/run_openarm_teleop_udp_record.sh
```

このスクリプトがCAN設定、左右のbilateral control、dora recorder、UI、および収録後の
LeRobot変換をまとめて実行します。dora側からアームへ制御指令は送りません。

## 1. 前提

リポジトリは次の配置を想定しています。

```text
/home/nakamura/gitrepo/
├── dora-openarm-data-collection/
├── openarm_teleop/
└── lerobot/                         # LeRobot変換・可視化を使う場合
```

CAN mappingは次のとおりです。

| アーム | leader | follower |
|---|---|---|
| right | `can0` | `can2` |
| left | `can1` | `can3` |

起動前に4台すべての電源とCAN mappingを確認してください。アームの割り当て間違いや
電源OFFのアームがある状態では、追従不能や振動が発生する可能性があります。

## 2. 初回セットアップ

dora側のApptainer imageとPython環境を準備します。

```bash
cd /home/nakamura/gitrepo/dora-openarm-data-collection
git submodule update --init --recursive

apptainer build --fakeroot --force \
  apptainer/dora_openarm_data_collection.sif \
  apptainer/dora_openarm_data_collection.def

./apptainer/dora_openarm_exec.sh \
  ./apptainer/setup_python_env.sh \
  dataflow-openarm-teleop-udp-no-camera.yaml \
  dataflow-openarm-teleop-udp-d435.yaml
```

`openarm_teleop`側には、Apptainer imageと`bilateral_control`が必要です。

```bash
cd /home/nakamura/gitrepo/dora-openarm-data-collection
test -f ../openarm_teleop/openarm_teleop.sif
test -x ../openarm_teleop/build/bilateral_control
```

未作成の場合は
[openarm_teleopのApptainer手順](../../openarm_teleop/APPTAINER_TELEOP_SETUP.md)
に従ってビルドしてください。

## 3. テレオペを起動する

### カメラあり（通常）

```bash
cd /home/nakamura/gitrepo/dora-openarm-data-collection

ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4,right_wrist=/dev/video6 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

起動時にカメラのread testを行ってからアームを有効化します。複数カメラの場合は
`CAMERA_MAP=front=/dev/video4,wrist=/dev/video8`のようにカンマで追加します。

### カメラなし

```bash
cd /home/nakamura/gitrepo/dora-openarm-data-collection
./apptainer/run_openarm_teleop_udp_record.sh
```

dataset名を固定する場合は`NAME`を追加します。

```bash
NAME=pick_place_001 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

起動ログでは、少なくとも次を確認してください。

```text
[INFO] Home position: J1=15 deg backward, J2=15 deg outward, J4=0 rad
[INFO] Left J7 tuning profile: validated
[INFO] Bilateral startup barrier validated: ...
[INFO] Bilateral startup barrier released; starting control threads
[INFO] Batch startup complete.
```

通常起動では`AdjustPosition()`がJ4を曲げず`0 rad`に保ち、J1でアーム全体を後方へ
`15 deg`移動したうえで、J2を外側へ`15 deg`開きます。左右は鏡像のため、内部では
左J1を正・右J1を負、左J2を負・右J2を正の角度に設定します。
J7の自発運動、意図と逆方向の移動、振動、急加速が見られた場合は、直ちにCtrl+Cまたは
電源遮断で停止してください。

実機確認済みの既定値はJ1、J2ともに15度です。後方への角度は`HOME_J1_BACK_DEG`、
外側への角度は`HOME_J2_OUT_DEG`で変更できます。

```bash
HOME_J1_BACK_DEG=15 HOME_J2_OUT_DEG=15 HOME_J4_RAD=0 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

## 4. Episodeを収録する

起動ログに表示されたUI URL（通常は`http://127.0.0.1:8000`）を開きます。
ポートが使用中の場合は空きポートが自動選択されるため、必ず表示されたURLを使用してください。

1. `Start`でepisodeを開始する
2. leaderを操作してteleopを行う
3. `Success`または`Fail`でepisodeを確定する
4. 必要な回数だけ繰り返す
5. `Quit`で収録全体を終了する

`curl`を使う場合は次のとおりです。ポートはUI URLに合わせて変更してください。

```bash
curl -X POST http://127.0.0.1:8000/start
curl -X POST http://127.0.0.1:8000/success   # または /fail
curl -X POST http://127.0.0.1:8000/quit
```

- 開始中のepisodeを`Success`または`Fail`で閉じる前に、次の`Start`を押さないでください。
- この構成では`/arm/start`と`/arm/stop`を使用しません。
- `Quit`後も、LeRobot変換完了または終了メッセージが出るまでterminalを閉じないでください。

### ライブカメラを確認する

カメラありで起動すると、同じUIに`CAMERA_MAP`の名前ごとのプレビューカードが自動追加されます。
カードには最新画像、収録streamのFPS・jitter、解像度、最終画像の経過時間を表示します。1秒以上
画像が届かない場合は`STALE`になります。

プレビューは既定で10 Hz、収録は`CAMERA_FPS`（既定30 Hz）のままです。FPS監視は全frameで行い、
カメラノードが生成したJPEGのコピーとブラウザ取得だけを表示頻度までに抑えます。UI入力は古い画像を
捨てて最新を優先し、カメラごとに最新の1枚だけを保持するため、プレビュー遅延が収録側へ波及しません。
プレビュー頻度を変更、または無効化する場合は次のように起動します。

```bash
ENABLE_CAMERA_PREVIEW=1 CAMERA_PREVIEW_FPS=5 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4,wrist1=/dev/video8 \
  ./apptainer/run_openarm_teleop_udp_record.sh

# 画像を送らずFPS・jitterだけ表示する
ENABLE_CAMERA_PREVIEW=0 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4,wrist1=/dev/video8 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

ブラウザを複数開くと、クライアント数に比例してプレビュー帯域が増えます。通常は収録操作に使う
1画面だけを開いてください。

## 5. 左J7の固定設定

左J7には実機確認済みの`validated`プロファイルが既定で適用されます。
右アーム、左J1〜J6、グリッパーは変更しません。

| 項目 | can1 leader J7 | can3 follower J7 |
|---|---:|---:|
| Kp | `20.0` | `25.0` |
| Kd | `0.2` | `0.2` |
| gravity scale | `0.95` | `0.95` |
| Fc scale | `0.25` | `0.25` |
| Fv scale | `0.25` | `0.25` |
| Fo scale | `0.15` | `0.15` |
| 実効Fo | `-0.00885 Nm` | `-0.00885 Nm` |

通常起動ではJ7の環境変数を指定する必要はありません。Enactic公式値へ戻す場合だけ
`LEFT_J7_TUNING_PROFILE=official`を指定します。

```bash
LEFT_J7_TUNING_PROFILE=official \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

## 6. 収録結果

`Quit`で正常終了すると、`NAME`を基準に次を生成します。

- OpenArmDataset: `<NAME>/`
- success LeRobotDataset: `<NAME>_success_lerobot/`
- fail LeRobotDataset: `<NAME>_fail_lerobot/`
- Rerun data: `<NAME>_success_lerobot_viz/`、`<NAME>_fail_lerobot_viz/`

fail episodeがない場合、fail側は作成されません。LeRobot変換を行わずOpenArmDatasetだけを
保存する場合は`AUTO_CONVERT_LEROBOT=0`を付けて起動します。

### 保存先を変更する

既定ではリポジトリ直下へ保存します。OpenArmDataset、変換後のLeRobotDataset、Rerun dataを
まとめて別の場所へ保存する場合は、書き込み可能な絶対pathを`OUTPUT_BASE_DIR`へ指定します。

```bash
OUTPUT_BASE_DIR=/mnt/data/openarm_datasets \
  NAME=pick_spoon_001 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

この例では次の構成になります。

```text
/mnt/data/openarm_datasets/
├── pick_spoon_001/
├── pick_spoon_001_success_lerobot/
├── pick_spoon_001_fail_lerobot/
├── pick_spoon_001_success_lerobot_viz/
└── pick_spoon_001_fail_lerobot_viz/
```

保存先は必要に応じて作成され、書き込み可能かをCAN設定・アーム起動より前に検査します。リポジトリ
外のpathはDora、LeRobot変換、可視化の各Apptainerへ同じ絶対pathでbindされます。
`LEROBOT_*_OUTPUT_ROOT`を相対pathで上書きした場合も`OUTPUT_BASE_DIR`を基準に解決します。
`J7_TRACE_SAMPLES`を有効にした場合のtraceも同じ場所へ保存します。

外部保存した`.rrd`を後からViewerで開く場合も保存先を渡します。

```bash
OUTPUT_BASE_DIR=/mnt/data/openarm_datasets \
  ./apptainer/rerun_viewer.sh \
  /mnt/data/openarm_datasets/pick_spoon_001_success_lerobot_viz/local_pick_spoon_001_success_episode_0.rrd
```

### テレオペ中のRerun表示（オプション）

通常収録ではWeb UIだけを使用します。画像履歴やRerunのtimelineが必要なデバッグ時だけ、先に
別terminalでViewerを起動します。メモリ上限を必ず指定してください。

```bash
cd /home/nakamura/gitrepo/dora-openarm-data-collection
./apptainer/rerun_viewer.sh --port 9876 \
  --memory-limit 512MB --server-memory-limit 256MB
```

Viewerの起動後、収録側を`ENABLE_RERUN_PREVIEW=1`付きで開始します。

```bash
cd /home/nakamura/gitrepo/dora-openarm-data-collection
ENABLE_RERUN_PREVIEW=1 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4,wrist1=/dev/video8 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

Viewerへ接続できない場合は、CAN設定やアーム起動より前に処理を中止します。初回だけ、固定した
`dora-rerun`とRerun SDKをdora側のvenvへdownloadするため時間と約400 MBの追加disk容量が
必要です。Rerun側は全カメラframeを時系列で保持するため、Web UIよりCPU・RAM負荷が高くなります。
特に起動ログへ`Software rasterizer detected`と出る環境では常用せず、Web UIを使用してください。

接続先を変更する場合はproxy pathを含む完全なURLを指定します。

```bash
RERUN_SERVER_ADDR=rerun+http://127.0.0.1:9877/proxy \
  ENABLE_RERUN_PREVIEW=1 ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

### Rerun Viewerだけを起動する

datasetや`.rrd`を指定せず、空のRerun ViewerとgRPC serverを起動する場合は次を実行します。

```bash
cd /home/nakamura/gitrepo/dora-openarm-data-collection
./apptainer/rerun_viewer.sh
```

Rerun CLIの引数はそのまま渡せます。例えば別ポートで新しいViewerを起動する場合は
`./apptainer/rerun_viewer.sh --new`を使います。GUI起動には`DISPLAY`が設定されたデスクトップ環境が
必要です。描画backendは、NVIDIA driverが利用可能な場合はGPU、それ以外はMesa Vulkanを自動選択します。
`LEROBOT_OPENARM_NV=0`でMesa Vulkan、`LEROBOT_OPENARM_NV=1`でNVIDIAを明示的に選択できます。
Viewerのファイル選択ダイアログを使うため、ホストのXDG runtimeとユーザーD-Busも自動的に
containerへ引き渡します。

`libxkbcommon-x11.so.0`がないと表示された場合は、LeRobotのApptainer imageが古いため、
現在のdefinitionから再ビルドします。

```bash
cd /home/nakamura/gitrepo/lerobot
apptainer build --fakeroot --force \
  apptainer/lerobot_openarm.sif apptainer/lerobot_openarm.def
```

## 7. よく使うオプション

| 変数 | 用途 | 既定値 |
|---|---|---|
| `NAME` | dataset名 | timestamp付き自動生成 |
| `OUTPUT_BASE_DIR` | OpenArm・LeRobot・Rerun dataの保存基準directory | リポジトリ直下 |
| `PORT` | UIの開始ポート | `8000` |
| `CAMERA_MAP` | 保存名とdeviceの対応 | 未指定 |
| `ENABLE_CAMERA_PREVIEW` | Web UIへ最新画像を表示 | `1` |
| `CAMERA_PREVIEW_FPS` | Web UIの表示頻度（収録FPSには影響しない） | `10` |
| `ENABLE_RERUN_PREVIEW` | テレオペ中のRerun転送 | `0` |
| `RERUN_SERVER_ADDR` | Rerun Viewerのproxy URL | `rerun+http://127.0.0.1:9876/proxy` |
| `HOME_J1_BACK_DEG` | J1で後方へ移動する角度（`0`〜`30`度） | `15` |
| `HOME_J2_OUT_DEG` | J2で外側へ開く角度（`0`〜`30`度） | `15` |
| `HOME_J4_RAD` | J4のホーム角（`0`〜`2.443461 rad`） | `0` |
| `LEFT_J7_TUNING_PROFILE` | `validated`または`official` | `validated` |
| `J7_TRACE_SAMPLES` | 左J7起動traceのサンプル数 | `0` |
| `AUTO_CONVERT_LEROBOT` | 終了後のLeRobot変換 | `1` |
| `AUTO_GENERATE_LEROBOT_VIZ` | Rerun data生成 | `1` |

全オプションは次で確認できます。

```bash
./apptainer/run_openarm_teleop_udp_record.sh --help
```

### J7 traceを採取する場合

```bash
NAME=j7_check J7_TRACE_SAMPLES=5000 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh

python3 tools/analyze_j7_startup_trace.py j7_check_j7_trace
```

traceは観測専用で、制御を安全化する機能ではありません。

## 8. トラブルシューティング

### カメラを開けない

```bash
./apptainer/dora_openarm_exec.sh \
  python tools/check_realsense_video.py --max-index 6
```

permission errorの場合はユーザーを`video` groupへ追加し、再ログインしてください。

```bash
sudo usermod -aG video "$USER"
```

### CAN deviceが見えない

```bash
ip -brief link show type can
```

`can0`〜`can3`が存在しない場合は、USB-CAN adapter、アーム電源、接続を確認してください。
CAN bitrate等の設定は通常、起動スクリプトが自動で行います。

### ゼロ姿勢で関節角がずれている

モーターのゼロ校正値へ場当たり的なoffsetを追加せず、teleopをすべて停止してから
[OpenArm公式のzero position calibration](https://docs.openarm.dev/1.0/software/setup/motor-config/)
を1台ずつ実施してください。校正中は関節が機械ストッパーまで動くため、4台同時に実行しないでください。
