# OpenArm テレオペ収録（Apptainer）

この文書では、`openarm_teleop`でbilateralまたはunilateral controlを動かし、doraでUDP telemetryと
カメラ画像を収録する推奨手順だけを説明します。通常は次の一括起動スクリプトを使用します。

```text
apptainer/run_openarm_teleop_udp_record.sh
```

このスクリプトがCAN設定、左右のteleop control、dora recorder、UI、および収録後の
LeRobot変換をまとめて実行します。dora側からアームへ制御指令は送りません。

## 1. 前提

リポジトリは次の配置を想定しています。

```text
${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/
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
cd ${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/dora-openarm-data-collection
git submodule update --init --recursive

apptainer build --fakeroot --force \
  apptainer/dora_openarm_data_collection.sif \
  apptainer/dora_openarm_data_collection.def

./apptainer/dora_openarm_exec.sh \
  ./apptainer/setup_python_env.sh \
  dataflow-openarm-teleop-udp-no-camera.yaml \
  dataflow-openarm-teleop-udp-d435.yaml
```

`openarm_teleop`側には、Apptainer imageと使用するモードのcontrol binaryが必要です。

```bash
cd ${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/dora-openarm-data-collection
test -f ../openarm_teleop/openarm_teleop.sif
test -x ../openarm_teleop/build/bilateral_control
test -x ../openarm_teleop/build/unilateral_control
```

未作成の場合は
[openarm_teleopのApptainer手順](../../openarm_teleop/APPTAINER_TELEOP_SETUP.md)
に従ってビルドしてください。

## 3. テレオペを起動する

### カメラあり（通常）

```bash
cd "${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/dora-openarm-data-collection"

SHUTDOWN_REPLAY_SPEED=0.75 \
TELEOP_MODE=bilateral \
ENABLE_CAMERA=1 \
CAMERA_MAP=left_wrist=/dev/video8,front=/dev/video6,right_wrist=/dev/video0 \
AUTO_GENERATE_LEROBOT_VIZ=0 \
./apptainer/run_openarm_teleop_udp_record.sh
```

起動時にカメラのread testを行ってからアームを有効化します。複数カメラの場合は
`CAMERA_MAP=front=/dev/video4,wrist=/dev/video8`のようにカンマで追加します。

### カメラなし

```bash
cd ${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/dora-openarm-data-collection
./apptainer/run_openarm_teleop_udp_record.sh
```

huggingface upload
```
cd ~/gitrepo/openarm-bilateral-teleop-lerobot-deploy

OPENARM_HF_REPO_ID="nkmurst/openarm_teleop_udp_d435_20260721_175116_fail_lerobot"

apptainer exec \
  --bind "$PWD/dora-openarm-data-collection:/workspace/dora-openarm-data-collection" \
  --bind "$PWD/lerobot:/workspace/lerobot" \
  --env PYTHONPATH=/workspace/lerobot/src \
  --env "OPENARM_HF_REPO_ID=$OPENARM_HF_REPO_ID" \
  lerobot/apptainer/lerobot_openarm.sif \
  python - <<'PY'
import os
from lerobot.datasets import LeRobotDatasetcd

dataset = LeRobotDataset(
    repo_id=os.environ["OPENARM_HF_REPO_ID"],
    root="/workspace/dora-openarm-data-collection/"
         "openarm_teleop_udp_d435_20260721_175116_fail_lerobot",
)

print(dataset)

dataset.push_to_hub(
    private=True,
    license=None,
)

print(f"Uploaded: https://huggingface.co/datasets/{dataset.repo_id}")
PY
```

### Unilateralテレオペ

`TELEOP_MODE=unilateral`を付けると、左右ともleaderからfollowerへの一方向追従で起動します。
操作反力はleaderへ返しませんが、UDP telemetry、Web UI、episode収録、LeRobot変換は
bilateral modeと同じ形式で動作します。`TELEOP_MODE`を省略した場合は従来どおり
`bilateral`です。

```bash
cd ${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/dora-openarm-data-collection

TELEOP_MODE=unilateral \
  OUTPUT_BASE_DIR=/mnt/data/openarm_datasets \
  ENABLE_CAMERA=1 \
  CAMERA_MAP=left_wrist=/dev/video8,front=/dev/video4,right_wrist=/dev/video6 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

起動ログの`[INFO] Teleop mode=unilateral`を確認してください。J7 startup traceは
bilateral固有のため、unilateral modeでは`J7_TRACE_SAMPLES=0`のまま使用します。

dataset名を固定する場合は`NAME`を追加します。

```bash
NAME=pick_place_001 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

起動ログでは、少なくとも次を確認してください。

```text
[INFO] Home position: J1=0 deg backward, J2=0 deg outward, J4=0 rad
[INFO] Teleop mode=bilateral
[INFO] Bilateral J7 tuning profile: validated
[INFO] Right J7 settings mirror the resolved left J7 settings.
[INFO] Bilateral startup barrier validated: ...
[INFO] Bilateral startup barrier released; starting control threads
[INFO] Batch startup complete.
```

通常起動では`AdjustPosition()`がleader/followerの左右アームJ1〜J7とグリッパーを、
`openarm_v1_motor_zero`座標の`0`へ移動します。J1を後方へ動かすoffset、J2を外側へ開く
offset、J4の曲げは既定では加えません。その後、既定の
`STARTUP_TRAJECTORY_PROFILE=task_ready_20260718_180030`を左右同期で再生し、各側のleaderと
followerをタスク開始姿勢へ移動してからbilateral制御を開始します。
左右両側の再生完了が確認されるまで、収録用のDora recorder/UIは起動しません。
J7の自発運動、意図と逆方向の移動、振動、急加速が見られた場合は、直ちにCtrl+Cまたは
電源遮断で停止してください。

既定値はJ1、J2ともに0度、J4は`0 rad`です。clearance確保のため意図的に変更する場合だけ、
後方への角度を`HOME_J1_BACK_DEG`、外側への角度を`HOME_J2_OUT_DEG`で指定します。

```bash
HOME_J1_BACK_DEG=0 HOME_J2_OUT_DEG=0 HOME_J4_RAD=0 \
  STARTUP_TRAJECTORY_PROFILE=task_ready_20260718_180030 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

従来どおりゼロ姿勢から直接bilateral制御を開始する場合は、
`STARTUP_TRAJECTORY_PROFILE=none`を指定します。再生速度は
`STARTUP_TRAJECTORY_SPEED`（`0.1`〜`2.0`）、ゼロ姿勢の実測値から収録軌道の先頭へ移る
補間時間は`STARTUP_TRAJECTORY_BLEND_SEC`（`0`〜`10`秒）で変更できます。速度倍率を下げても
モーターへの制御指令は常に1 kHzで送信し、100 Hzの収録点間を線形補間します。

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
カードには表示名、DoraのCamera ID（例：`camera_front`）、V4L2 device（例：`/dev/video4`）、
最新画像、収録streamのFPS・jitter、解像度、最終画像の経過時間を表示します。1秒以上
画像が届かない場合は`STALE`になります。

テレオペ中に3台の露光をまとめてマニュアル設定する場合は、別terminalで次を実行します。

```bash
./apptainer/set_camera_manual_exposure.sh manual
```

既定値はleft wrist=`/dev/video0`（exposure 180、gain 20）、front=`/dev/video6`
（exposure 180、gain 64）、right wrist=`/dev/video8`（exposure 180、gain 20）です。
UIの`Device:`表示と異なる場合は環境変数で上書きします。

```bash
LEFT_WRIST_CAMERA_DEVICE=/dev/video8 \
FRONT_CAMERA_DEVICE=/dev/video6 \
RIGHT_WRIST_CAMERA_DEVICE=/dev/video0 \
LEFT_WRIST_EXPOSURE=160 FRONT_EXPOSURE=180 RIGHT_WRIST_EXPOSURE=160 \
LEFT_WRIST_GAIN=15 FRONT_GAIN=64 RIGHT_WRIST_GAIN=15 \
  ./apptainer/set_camera_manual_exposure.sh manual
```

現在値の確認と自動露光への復帰は次のとおりです。

```bash
./apptainer/set_camera_manual_exposure.sh status
./apptainer/set_camera_manual_exposure.sh auto
```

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

## 5. 左右J7の固定設定

実機確認済みの左J7 `validated`プロファイルを、右J7にも既定で同じ値として適用します。
左右のJ1〜J6とグリッパーは変更しません。

| 項目 | 左can1 leader J7 | 左can3 follower J7 | 右can0 leader J7 | 右can2 follower J7 |
|---|---:|---:|---:|---:|
| Kp | `20.0` | `25.0` | `20.0` | `25.0` |
| Kd | `0.2` | `0.2` | `0.2` | `0.2` |
| gravity scale | `0.95` | `0.95` | `0.95` | `0.95` |
| Fc scale | `0.25` | `0.25` | `0.25` | `0.25` |
| Fv scale | `0.25` | `0.25` | `0.25` | `0.25` |
| Fo scale | `0.15` | `0.15` | `0.15` | `0.15` |
| 実効Fo | `-0.00885 Nm` | `-0.00885 Nm` | `-0.00885 Nm` | `-0.00885 Nm` |

通常起動ではJ7の環境変数を指定する必要はありません。右の各`RIGHT_*`設定は、対応する
解決後の`LEFT_*`設定を継承します。このため左を個別調整した場合も、右を明示的に上書きしない限り
同じ値が適用されます。Enactic公式値へ左右とも戻す場合だけ`J7_TUNING_PROFILE=official`を指定します。

```bash
J7_TUNING_PROFILE=official \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

既存の`LEFT_J7_TUNING_PROFILE`は互換aliasとして使用できます。

## 6. 収録結果

`Quit`で正常終了すると、`NAME`を基準に次を生成します。

- OpenArmDataset: `<NAME>/`
- success LeRobotDataset: `<NAME>_success_lerobot/`
- fail LeRobotDataset: `<NAME>_fail_lerobot/`
- Rerun data: `<NAME>_success_lerobot_viz/`、`<NAME>_fail_lerobot_viz/`

生成されるLeRobot Datasetの`meta/info.json`には、実機デプロイクラスと同じ
`"robot_type": "bi_openarm_follower"`が記録されます。

入力メタデータには、実機構成と変換契約としてOpenArm `v1.1`、description profile `v10`
（`openarm_description 1.0.4`）、`openarm_v1_motor_zero`座標、radian、
`joint_1`〜`joint_7`・`gripper`の順序を記録します。変換器はこの宣言が欠ける、または
v2など別の値になっている場合、既定で変換を中止します。場当たり的なjoint offsetは適用しません。

変換後の`openarm_conversion.json`には、radianからdegreeへの変換、left/right順、公式v1物理制限、
LeRobotデプロイ時の安全制限、およびaction/observationの制限逸脱を記録します。逸脱値は学習データから
削除・clipされません。既定では警告を出して変換を継続しますが、収録を不合格にする場合は次のように
strict modeで起動します。

```bash
LEROBOT_LIMIT_POLICY=error LEROBOT_LIMIT_TOLERANCE_DEG=0.5 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

デプロイ側では左右それぞれに`side=left` / `side=right`を指定してください。現在のLeRobot実装は
同じ物理制限内にある側別の安全制限でcommandをclipし、接続時にmotor zeroを書き換えません。
full-size OpenArm v1/v1.1へ`lerobot-calibrate`は使用しません。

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
J7のstartup traceも同じ場所へ保存します。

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
cd ${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/dora-openarm-data-collection
./apptainer/rerun_viewer.sh --port 9876 \
  --memory-limit 512MB --server-memory-limit 256MB
```

Viewerの起動後、収録側を`ENABLE_RERUN_PREVIEW=1`付きで開始します。

```bash
cd ${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/dora-openarm-data-collection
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
cd ${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/dora-openarm-data-collection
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
cd ${HOME}/gitrepo/openarm-bilateral-teleop-lerobot-deploy/lerobot
apptainer build --fakeroot --force \
  apptainer/lerobot_openarm.sif apptainer/lerobot_openarm.def
```

## 7. よく使うオプション

| 変数 | 用途 | 既定値 |
|---|---|---|
| `NAME` | dataset名 | timestamp付き自動生成 |
| `OUTPUT_BASE_DIR` | OpenArm・LeRobot・Rerun dataの保存基準directory | リポジトリ直下 |
| `USE_SUDO` | CAN・Apptainer操作にsudoを使用 | `1` |
| `PORT` | UIの開始ポート | `8000` |
| `CAMERA_MAP` | 保存名とdeviceの対応 | 未指定 |
| `ENABLE_CAMERA_PREVIEW` | Web UIへ最新画像を表示 | `1` |
| `CAMERA_PREVIEW_FPS` | Web UIの表示頻度（収録FPSには影響しない） | `10` |
| `ENABLE_RERUN_PREVIEW` | テレオペ中のRerun転送 | `0` |
| `RERUN_SERVER_ADDR` | Rerun Viewerのproxy URL | `rerun+http://127.0.0.1:9876/proxy` |
| `HOME_J1_BACK_DEG` | J1で後方へ移動する角度（`0`〜`30`度） | `0` |
| `HOME_J2_OUT_DEG` | J2で外側へ開く角度（`0`〜`30`度） | `0` |
| `HOME_J4_RAD` | J4のホーム角（`0`〜`2.443461 rad`） | `0` |
| `STARTUP_TRAJECTORY_PROFILE` | bilateral開始前に再生する組み込み軌道、または`none` | `task_ready_20260718_180030` |
| `STARTUP_TRAJECTORY_SPEED` | 収録軌道の再生速度倍率（`0.1`〜`2.0`） | `1.0` |
| `STARTUP_TRAJECTORY_BLEND_SEC` | ゼロ姿勢実測値から軌道先頭までの補間時間 | `1.0` |
| `J7_TUNING_PROFILE` | 左右J7へ適用する`validated`または`official` | `validated` |
| `J7_TRACE_SAMPLES` | 左右J7起動traceのサンプル数（各controller） | `0` |
| `AUTO_CONVERT_LEROBOT` | 終了後のLeRobot変換 | `1` |
| `LEROBOT_ROBOT_TYPE` | `meta/info.json`へ記録するLeRobot実機クラス | `bi_openarm_follower` |
| `LEROBOT_SOURCE_CONTRACT_POLICY` | v1.1座標メタデータ不一致時の`error`/`warn`/`ignore` | `error` |
| `LEROBOT_LIMIT_POLICY` | 物理・デプロイ制限逸脱時の`error`/`warn`/`ignore` | `warn` |
| `LEROBOT_LIMIT_TOLERANCE_DEG` | 関節制限監査の許容幅（degree） | `0.5` |
| `AUTO_GENERATE_LEROBOT_VIZ` | Rerun data生成 | `1` |

全オプションは次で確認できます。

```bash
./apptainer/run_openarm_teleop_udp_record.sh --help
```

CANが設定済みで、実行ユーザーが4つのSocketCANへ接続できる環境では、対話sudoなしでも起動できます。

```bash
USE_SUDO=0 CONFIGURE_CAN=0 \
  ./apptainer/run_openarm_teleop_udp_record.sh
```

### J7 traceを採取する場合

```bash
NAME=j7_check J7_TRACE_SAMPLES=5000 \
  ENABLE_CAMERA=1 CAMERA_MAP=front=/dev/video4 \
  ./apptainer/run_openarm_teleop_udp_record.sh

python3 tools/analyze_j7_startup_trace.py j7_check_j7_trace
```

traceは観測専用で、制御を安全化する機能ではありません。
出力directoryには左右leader/followerの4ファイルが生成され、同じPDゲインとfeedforward設定が
適用されたことを比較できます。

### 指定した1台だけをゼロ姿勢へ移動する

ここで指定するIDはモーター共通のCAN arbitration IDではなく、`can0`のようなSocketCAN portです。
teleop、Dora、LeRobotのcontrollerをすべて停止し、対象アームの周囲から人と障害物を除いてから
次を実行します。確認promptには表示されたport名を入力します。

```bash
# 右leaderだけ
./apptainer/move_openarm_to_zero.sh can0

# 右followerだけ
./apptainer/move_openarm_to_zero.sh can2

# 左leaderだけ
./apptainer/move_openarm_to_zero.sh can1

# 左followerだけ
./apptainer/move_openarm_to_zero.sh can3
```

scriptは指定portだけを開き、現在角度からJ1〜J7とgripperの保存済みmotor zero（0 degree）へ
cubic smoothstepで移動します。既定の最大指令速度は`10 degree/s`で、移動時間は開始角度から
自動計算されます。CAN応答欠落、開始時の運動、過速度、追従誤差、想定外の関節角を検出すると
停止し、成功・失敗・Ctrl+Cのいずれでも最後に対象portのtorqueを無効化します。
motor zeroの書き込みやzero calibrationは行いません。

終了後も0姿勢を保持する必要がある場合は`--hold`を指定します。Ctrl+Cで保持を終了するとtorqueが
無効になるため、アームを支えてください。

```bash
./apptainer/move_openarm_to_zero.sh can0 --hold
```

非対話実行では、port割り当てを別途確認した上で`--yes`を指定します。

```bash
./apptainer/move_openarm_to_zero.sh can0 --yes
```

### MIT commandの安全検査

MIT commandに`NaN`/`Inf`、またはモーター固有の位置・速度・トルク制限外の値が
生じた場合は、`[SAFETY] Rejecting MIT command`を出力します。そのcommandは送信せず、
対象OpenArmのモーターを無効化します。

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
[OpenArm公式のzero position calibration](https://docs.openarm.dev/software/setup/motor-config/)
を1台ずつ実施してください。校正中は関節が機械ストッパーまで動くため、4台同時に実行しないでください。

この文書のCAN mappingでは次の対応です。各commandの終了と姿勢を確認してから次へ進みます。

```bash
apptainer exec ../openarm_teleop/openarm_teleop.sif \
  openarm-can-zero-position-calibration --canport can0 --arm-side right_arm  # right leader
apptainer exec ../openarm_teleop/openarm_teleop.sif \
  openarm-can-zero-position-calibration --canport can2 --arm-side right_arm  # right follower
apptainer exec ../openarm_teleop/openarm_teleop.sif \
  openarm-can-zero-position-calibration --canport can1 --arm-side left_arm   # left leader
apptainer exec ../openarm_teleop/openarm_teleop.sif \
  openarm-can-zero-position-calibration --canport can3 --arm-side left_arm   # left follower
```

校正直後に、4台が校正終了時のゼロ姿勢を物理的に保持している状態でtorque-off確認を行います。
アームを先に支持してください。この環境ではOpenArm CAN 1.2.9 Python bindingのbatch受信がstate cacheを
安定して更新しなかったため、次のscriptはLeRobotのDamiao transportからidempotentなdisableを1台ずつ
再送し、対応する応答から状態を読みます。torque enable、MIT control、motor zero書き込みは行いません。
`openarm-can-cli monitor`は内部でmotorをenableするため、この確認には使用しません。

```bash
mkdir -p calibration_logs
./apptainer/verify_openarm_zero_state.sh \
  --output-json calibration_logs/zero_after_calibration.json
```

既定では`can0 can2 can1 can3`の順に20 sampleを取得し、各関節の平均位置が±2 degree以内、
最大絶対速度が3 degree/s以内、temperature付きのstate responseを受信できた場合に合格します。
閾値超過は終了code 2、通信・実行errorは終了code 1です。torque off後にアームが動いた場合は
現在姿勢がzeroではないため、閾値超過だけで校正失敗とは判定しないでください。


### CAN ネットワークが落ちている
CANの各IDに設定を再セットする
```./can_recovery.sh```