<?php
chdir(__DIR__);
putenv('PYTHONIOENCODING=utf-8');

function find_python_cmd() {
    $candidates = ['python', 'py -3'];

    foreach ($candidates as $cmd) {
        $test = @shell_exec("$cmd --version 2>&1");
        if ($test && stripos($test, 'Python 3') !== false) {
            return $cmd;
        }
    }

    $paths = [];

    $localAppData = getenv('LOCALAPPDATA');
    if ($localAppData) {
        $localMatches = glob($localAppData . '\\Programs\\Python\\Python3*\\python.exe');
        if ($localMatches !== false) {
            $paths = array_merge($paths, $localMatches);
        }
    }

    $rootMatches = glob('C:\\Python3*\\python.exe');
    if ($rootMatches !== false) {
        $paths = array_merge($paths, $rootMatches);
    }

    $progMatches = glob('C:\\Program Files\\Python3*\\python.exe');
    if ($progMatches !== false) {
        $paths = array_merge($paths, $progMatches);
    }

    foreach ($paths as $exe) {
        if (is_file($exe)) {
            return '"' . $exe . '"';
        }
    }

    return null;
}

if (isset($_GET['action'])) {
    $action = $_GET['action'];
} else {
    $action = 'init';
}

$py = find_python_cmd();

if (!$py) {
    header('Content-Type: application/json; charset=utf-8');
    echo json_encode([
        'info_html' => '<b>Error: Python 3 not found. Please install Python 3 on Windows with "Add Python to PATH" enabled, then restart XAMPP Apache.</b>',
        'bracket_html' => '<div>Unable to execute <code>tournament_bracket.py</code> (Windows uses <code>python</code> or <code>py -3</code>).</div>'
    ]);
    exit;
}

$script = escapeshellarg(__DIR__ . DIRECTORY_SEPARATOR . 'tournament_bracket.py');

if ($action === 'export') {
    header('Content-Type: text/csv; charset=utf-8');
    header('Content-Disposition: attachment; filename="tournament_participants.csv"');
    echo shell_exec("$py $script export");
    exit;
}

header('Content-Type: application/json; charset=utf-8');

if ($action === 'import') {
    $desc = [
        0 => ['pipe', 'r'],
        1 => ['pipe', 'w'],
        2 => ['pipe', 'w']
    ];
    $proc = proc_open("$py $script import", $desc, $pipes, __DIR__);
    if (is_resource($proc)) {
        fwrite($pipes[0], file_get_contents('php://input'));
        fclose($pipes[0]);

        $stdout = stream_get_contents($pipes[1]);
        $stderr = stream_get_contents($pipes[2]);
        fclose($pipes[1]);
        fclose($pipes[2]);
        $code = proc_close($proc);

        if ($stdout) {
            echo $stdout;
        } else {
            echo json_encode([
                'info_html' => '<b>Import failed (Exit ' . $code . ')</b>',
                'bracket_html' => '<pre>' . htmlspecialchars($stderr) . '</pre>'
            ]);
        }
    } else {
        echo json_encode([
            'info_html' => '<b>Unable to start Python subprocess</b>',
            'bracket_html' => ''
        ]);
    }
} elseif ($action === 'search') {
    $q = isset($_GET['q']) ? substr((string)$_GET['q'], 0, 200) : '';
    $desc = [
        0 => ['pipe', 'r'],
        1 => ['pipe', 'w'],
        2 => ['pipe', 'w']
    ];
    $proc = proc_open("$py $script search", $desc, $pipes, __DIR__);
    if (is_resource($proc)) {
        fwrite($pipes[0], $q);
        fclose($pipes[0]);

        $stdout = stream_get_contents($pipes[1]);
        $stderr = stream_get_contents($pipes[2]);
        fclose($pipes[1]);
        fclose($pipes[2]);
        proc_close($proc);

        if ($stdout) {
            echo $stdout;
        } else {
            echo json_encode([
                'ok' => false,
                'error' => $stderr ? $stderr : 'Error executing search'
            ]);
        }
    } else {
        echo json_encode([
            'ok' => false,
            'error' => 'Unable to start Python subprocess'
        ]);
    }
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
} else {
    $out = shell_exec("$py $script init 2>&1");
    if ($out) {
        echo $out;
    } else {
        echo json_encode(['info_html' => 'Error executing init', 'bracket_html' => '']);
    }
}
