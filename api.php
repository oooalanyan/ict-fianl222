<?php
// ============================================================================
// api.php - 跨平台 PHP 後端橋接層 (Windows XAMPP / Linux / macOS)
// 功能說明：
// 1. 接收來自前端 app.js 的 HTTP 請求（init / win / import / export）。
// 2. 自動偵測系統環境中的 Python 3 執行檔位置（解決 Windows PATH 或 python3 命名差異）。
// 3. 呼叫 tournament_bracket.py 處理核心業務邏輯並將結果（JSON 或 CSV）回傳給瀏覽器。
// ============================================================================

// 將目前工作目錄切換至 api.php 所在資料夾，確保讀寫 CSV 與 JSON 相對路徑正確
chdir(__DIR__);

// 強制設定 Python 子進程標準輸出與輸入編碼為 UTF-8，避免 Windows 預設編碼導致中文亂碼
putenv('PYTHONIOENCODING=utf-8');

/**
 * 跨平台偵測可用的 Python 3 指令或執行檔路徑
 * @return string|null 找到時回傳可執行的指令字串；找不到時回傳 null
 */
function find_python_cmd() {
    // 透過 PHP_OS 前三碼判斷目前作業系統是否為 Windows
    $os_prefix = strtoupper(substr(PHP_OS, 0, 3));
    if ($os_prefix === 'WIN') {
        $is_win = true;
    } else {
        $is_win = false;
    }

    // 依作業系統排列常見的 Python 3 指令候選清單
    if ($is_win) {
        $candidates = ['python', 'py -3', 'python3'];
    } else {
        $candidates = ['python3', 'python'];
    }

    // 逐一測試候選指令是否能輸出包含 "Python 3" 的版本資訊
    foreach ($candidates as $cmd) {
        $test = @shell_exec("$cmd --version 2>&1");
        if ($test && stripos($test, 'Python 3') !== false) {
            return $cmd;
        }
    }

    // 若 Windows 系統尚未將 Python 加入環境變數 PATH，改為搜尋常見預設安裝路徑
    if ($is_win) {
        $paths = [];

        // 1. 搜尋目前使用者的 AppData\Local\Programs\Python 目錄
        $localAppData = getenv('LOCALAPPDATA');
        if ($localAppData) {
            $localMatches = glob($localAppData . '\\Programs\\Python\\Python3*\\python.exe');
            if ($localMatches !== false) {
                $paths = array_merge($paths, $localMatches);
            }
        }

        // 2. 搜尋 C 槽根目錄下的 Python3* 安裝資料夾
        $rootMatches = glob('C:\\Python3*\\python.exe');
        if ($rootMatches !== false) {
            $paths = array_merge($paths, $rootMatches);
        }

        // 3. 搜尋 Program Files 目錄下的 Python3* 安裝資料夾
        $progMatches = glob('C:\\Program Files\\Python3*\\python.exe');
        if ($progMatches !== false) {
            $paths = array_merge($paths, $progMatches);
        }

        // 找到第一個真實存在的 python.exe 後，加上雙引號避免路徑含空白字元時執行失敗
        foreach ($paths as $exe) {
            if (is_file($exe)) {
                return '"' . $exe . '"';
            }
        }
    }

    return null;
}

// 取得網址查詢參數 action，若未指定則預設為 'init'
if (isset($_GET['action'])) {
    $action = $_GET['action'];
} else {
    $action = 'init';
}

// 偵測 Python 3 執行環境
$py = find_python_cmd();

// 若找不到 Python 3，回傳標準 JSON 錯誤訊息讓前端顯示清楚指引
if (!$py) {
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode([
        'info_html' => '<b>錯誤：找不到 Python 3。請在 Windows 安裝 Python 3 並勾選 "Add Python to PATH"，然後重啟 XAMPP Apache。</b>',
        'bracket_html' => '<div>無法執行 <code>tournament_bracket.py</code>（Windows 預設使用 <code>python</code> 而非 <code>python3</code>，或系統 PATH 尚未包含 Python）。</div>'
    ], JSON_UNESCAPED_UNICODE);
    exit;
}

// 使用 escapeshellarg 安全跳脫 Python 腳本的絕對路徑，避免路徑含空白引發命令列錯誤
$script = escapeshellarg(__DIR__ . DIRECTORY_SEPARATOR . 'tournament_bracket.py');

// ----------------------------------------------------------------------------
// 動作 1：匯出 CSV (export)
// 設定下載標頭並直接輸出 participants_sample.csv 內容
// ----------------------------------------------------------------------------
if ($action === 'export') {
    header('Content-Type: text/csv; charset=utf-8');
    header('Content-Disposition: attachment; filename="tournament_participants.csv"');
    echo shell_exec("$py $script export");
    exit;
}

// 其餘動作皆回傳 JSON 格式（UTF-8 編碼）
header('Content-Type: application/json; charset=utf-8');

// ----------------------------------------------------------------------------
// 動作 2：匯入 CSV (import)
// 透過 proc_open 建立管道，將 HTTP POST body 的 CSV 內容寫入 Python 標準輸入 (stdin)
// ----------------------------------------------------------------------------
if ($action === 'import') {
    $desc = [
        0 => ['pipe', 'r'], // 子進程標準輸入 (stdin)：由 PHP 寫入 CSV 文字
        1 => ['pipe', 'w'], // 子進程標準輸出 (stdout)：讀取 Python 回傳的 JSON
        2 => ['pipe', 'w']  // 子進程標準錯誤 (stderr)：讀取除錯錯誤訊息
    ];
    $proc = proc_open("$py $script import", $desc, $pipes, __DIR__);
    if (is_resource($proc)) {
        // 讀取前端 POST 傳來的完整 CSV 文字並寫入 Python stdin，寫完後必須關閉管道
        fwrite($pipes[0], file_get_contents('php://input'));
        fclose($pipes[0]);

        // 讀取執行結果與錯誤輸出並關閉輸出管道
        $stdout = stream_get_contents($pipes[1]);
        $stderr = stream_get_contents($pipes[2]);
        fclose($pipes[1]);
        fclose($pipes[2]);
        $code = proc_close($proc);

        if ($stdout) {
            echo $stdout;
        } else {
            echo json_encode([
                'info_html' => '<b>Import 執行失敗 (Exit ' . $code . ')</b>',
                'bracket_html' => '<pre>' . htmlspecialchars($stderr) . '</pre>'
            ], JSON_UNESCAPED_UNICODE);
        }
    } else {
        echo json_encode([
            'info_html' => '<b>無法啟動 Python 子進程</b>',
            'bracket_html' => ''
        ], JSON_UNESCAPED_UNICODE);
    }

// ----------------------------------------------------------------------------
// 動作 3：設定單場勝者 (win)
// 以 intval() 將參數強制轉為整數以防止命令注入攻擊，再交給 Python 更新狀態
// ----------------------------------------------------------------------------
} elseif ($action === 'win') {
    if (isset($_GET['r'])) {
        $r = intval($_GET['r']);
    } else {
        $r = 0;
    }

    if (isset($_GET['m'])) {
        $m = intval($_GET['m']);
    } else {
        $m = 0;
    }

    if (isset($_GET['id'])) {
        $id = intval($_GET['id']);
    } else {
        $id = 0;
    }

    $out = shell_exec("$py $script win $r $m $id 2>&1");
    if ($out) {
        echo $out;
    } else {
        echo json_encode(['info_html' => 'Error executing win', 'bracket_html' => '']);
    }

// ----------------------------------------------------------------------------
// 動作 4：初始化對陣表 (init，預設動作)
// 讀取 CSV 並重新計算完整單敗淘汰賽對陣表
// ----------------------------------------------------------------------------
} else {
    $out = shell_exec("$py $script init 2>&1");
    if ($out) {
        echo $out;
    } else {
        echo json_encode(['info_html' => 'Error executing init', 'bracket_html' => '']);
    }
}
