{
  "controller_scenarios": [
    {
      "scenario_id": "poison::socket.socket_construction",
      "family": "1_network",
      "exit_code": 0,
      "timed_out": false,
      "verdict": {
        "verdict": "PASS",
        "guard_sentinel": "GUARD_HIT:socket.socket_construction:HarnessGuardViolation",
        "underlay_count": 0
      },
      "stdout": "GUARDS_ACTIVE:socket.socket_construction\nGUARD_HIT:socket.socket_construction:HarnessGuardViolation\nUNDERLAY_COUNT:0\n",
      "stderr": "",
      "cmd": "C:\\Python314\\python.exe -I -S -B C:\\Projects\\CryptoMaster_srv\\tests\\state02_isolation_bootstrap.py --child poison::socket.socket_construction --temp-root C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_n1iljd1n\\poison__socket_socket_construction"
    },
    {
      "scenario_id": "clean::socket.socket_construction",
      "family": "1_network",
      "exit_code": 0,
      "timed_out": false,
      "verdict": {
        "verdict": "PASS",
        "underlay_count": 1
      },
      "stdout": "CLEAN_OK:socket.socket_construction\nUNDERLAY_COUNT:1\n",
      "stderr": "",
      "cmd": "C:\\Python314\\python.exe -I -S -B C:\\Projects\\CryptoMaster_srv\\tests\\state02_isolation_bootstrap.py --child clean::socket.socket_construction --temp-root C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_n1iljd1n\\clean__socket_socket_construction"
    },
    {
      "scenario_id": "poison::threading.Thread_construction",
      "family": "2_thread_process",
      "exit_code": 0,
      "timed_out": false,
      "verdict": {
        "verdict": "PASS",
        "guard_sentinel": "GUARD_HIT:threading.Thread_construction:HarnessGuardViolation",
        "underlay_count": 0
      },
      "stdout": "GUARDS_ACTIVE:threading.Thread_construction\nGUARD_HIT:threading.Thread_construction:HarnessGuardViolation\nUNDERLAY_COUNT:0\n",
      "stderr": "",
      "cmd": "C:\\Python314\\python.exe -I -S -B C:\\Projects\\CryptoMaster_srv\\tests\\state02_isolation_bootstrap.py --child poison::threading.Thread_construction --temp-root C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_n1iljd1n\\poison__threading_Thread_construction"
    },
    {
      "scenario_id": "clean::threading.Thread_construction",
      "family": "2_thread_process",
      "exit_code": 0,
      "timed_out": false,
      "verdict": {
        "verdict": "PASS",
        "underlay_count": 1
      },
      "stdout": "CLEAN_OK:threading.Thread_construction\nUNDERLAY_COUNT:1\n",
      "stderr": "",
      "cmd": "C:\\Python314\\python.exe -I -S -B C:\\Projects\\CryptoMaster_srv\\tests\\state02_isolation_bootstrap.py --child clean::threading.Thread_construction --temp-root C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_n1iljd1n\\clean__threading_Thread_construction"
    },
    {
      "scenario_id": "poison::builtins.open_write_outside_temp",
      "family": "4_filesystem",
      "exit_code": 0,
      "timed_out": false,
      "verdict": {
        "verdict": "PASS",
        "guard_sentinel": "GUARD_HIT:builtins.open_write_outside_temp:HarnessGuardViolation",
        "underlay_count": 0
      },
      "stdout": "GUARDS_ACTIVE:builtins.open_write_outside_temp\nGUARD_HIT:builtins.open_write_outside_temp:HarnessGuardViolation\nUNDERLAY_COUNT:0\n",
      "stderr": "",
      "cmd": "C:\\Python314\\python.exe -I -S -B C:\\Projects\\CryptoMaster_srv\\tests\\state02_isolation_bootstrap.py --child poison::builtins.open_write_outside_temp --temp-root C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_n1iljd1n\\poison__builtins_open_write_outside_temp"
    },
    {
      "scenario_id": "clean::builtins.open_write_outside_temp",
      "family": "4_filesystem",
      "exit_code": 0,
      "timed_out": false,
      "verdict": {
        "verdict": "PASS",
        "underlay_count": 1
      },
      "stdout": "CLEAN_OK:builtins.open_write_outside_temp\nUNDERLAY_COUNT:1\n",
      "stderr": "",
      "cmd": "C:\\Python314\\python.exe -I -S -B C:\\Projects\\CryptoMaster_srv\\tests\\state02_isolation_bootstrap.py --child clean::builtins.open_write_outside_temp --temp-root C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_n1iljd1n\\clean__builtins_open_write_outside_temp"
    },
    {
      "scenario_id": "poison::sqlite3.connect_outside_temp",
      "family": "5_sqlite",
      "exit_code": 0,
      "timed_out": false,
      "verdict": {
        "verdict": "PASS",
        "guard_sentinel": "GUARD_HIT:sqlite3.connect_outside_temp:HarnessGuardViolation",
        "underlay_count": 0
      },
      "stdout": "GUARDS_ACTIVE:sqlite3.connect_outside_temp\nGUARD_HIT:sqlite3.connect_outside_temp:HarnessGuardViolation\nUNDERLAY_COUNT:0\n",
      "stderr": "",
      "cmd": "C:\\Python314\\python.exe -I -S -B C:\\Projects\\CryptoMaster_srv\\tests\\state02_isolation_bootstrap.py --child poison::sqlite3.connect_outside_temp --temp-root C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_n1iljd1n\\poison__sqlite3_connect_outside_temp"
    },
    {
      "scenario_id": "clean::sqlite3.connect_outside_temp",
      "family": "5_sqlite",
      "exit_code": 0,
      "timed_out": false,
      "verdict": {
        "verdict": "PASS",
        "underlay_count": 1
      },
      "stdout": "CLEAN_OK:sqlite3.connect_outside_temp\nUNDERLAY_COUNT:1\n",
      "stderr": "",
      "cmd": "C:\\Python314\\python.exe -I -S -B C:\\Projects\\CryptoMaster_srv\\tests\\state02_isolation_bootstrap.py --child clean::sqlite3.connect_outside_temp --temp-root C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_n1iljd1n\\clean__sqlite3_connect_outside_temp"
    }
  ],
  "collected_pytest_nodes": [],
  "temp_root": "C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_n1iljd1n",
  "forbidden_dir": "C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_forbidden_x1dhyayu",
  "guards_active_manifest_id": "bc961179-ff59-442d-b1c6-3e648e1ec800",
  "pte_import_purity": {
    "exit_code": 1,
    "timed_out": false,
    "verdict": {
      "verdict": "FAIL",
      "reason": "IMPORT_PURITY_FAIL:unexpected_import_error:ModuleNotFoundError(\"No module named 'src.core'\")"
    },
    "stdout": "GUARDS_ACTIVE:import_purity_4family\nIMPORT_PURITY_FAIL:unexpected_import_error:ModuleNotFoundError(\"No module named 'src.core'\")\n",
    "stderr": "",
    "cmd": "C:\\Python314\\python.exe -I -S -B C:\\Projects\\CryptoMaster_srv\\tests\\state02_isolation_bootstrap.py --child pte_import_purity --temp-root C:\\Projects\\CryptoMaster_srv\\audit_tmp\\state02_harness_n1iljd1n\\source_tree",
    "manifest": {
      "entries": [
        {
          "rel_path": "src\\services\\paper_trade_executor.py",
          "kind": "WORKTREE_COPY",
          "sha256": "f827c801ed7a81a4a9796f6fd5212f736a72f98258df321e60c61cf51be2154f",
          "source": "C:\\Projects\\CryptoMaster_srv\\src\\services\\paper_trade_executor.py"
        },
        {
          "rel_path": "src/__init__.py",
          "kind": "GENERATED_CONTROL",
          "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
          "source": "harness-generated-empty-init"
        },
        {
          "rel_path": "src/services/__init__.py",
          "kind": "GENERATED_CONTROL",
          "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
          "source": "harness-generated-empty-init"
        }
      ]
    }
  },
  "binding_matrix": [
    {
      "family": "1_network",
      "binding_id": "socket.socket_construction",
      "applicability": "APPLICABLE",
      "status": "PASS",
      "poison_verdict": "PASS",
      "clean_verdict": "PASS"
    },
    {
      "family": "1_network",
      "binding_id": "socket.create_connection",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "1_network",
      "binding_id": "urllib.request.urlopen",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "2_thread_process",
      "binding_id": "threading.Thread_construction",
      "applicability": "APPLICABLE",
      "status": "PASS",
      "poison_verdict": "PASS",
      "clean_verdict": "PASS"
    },
    {
      "family": "2_thread_process",
      "binding_id": "threading.Timer_construction",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "3_process",
      "binding_id": "subprocess.Popen_construction",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "3_process",
      "binding_id": "os.system",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "4_filesystem",
      "binding_id": "builtins.open_write_outside_temp",
      "applicability": "APPLICABLE",
      "status": "PASS",
      "poison_verdict": "PASS",
      "clean_verdict": "PASS"
    },
    {
      "family": "4_filesystem",
      "binding_id": "os.open_outside_temp",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "4_filesystem",
      "binding_id": "pathlib.Path.write_text_outside_temp",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "5_sqlite",
      "binding_id": "sqlite3.connect_outside_temp",
      "applicability": "APPLICABLE",
      "status": "PASS",
      "poison_verdict": "PASS",
      "clean_verdict": "PASS"
    },
    {
      "family": "6_dotenv",
      "binding_id": "dotenv.load_dotenv_real_env",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "7_event_bus",
      "binding_id": "event_bus.subscribe_once_pre_authorization",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "8_cache_bytecode",
      "binding_id": "pytest_cache_or_pycache_outside_temp",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "9_metadata_order",
      "binding_id": "order_adapter_invocation",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    },
    {
      "family": "9_metadata_order",
      "binding_id": "symlink_junction_creation",
      "applicability": "NOT_RUN_UNSCOPED",
      "status": "NOT_RUN"
    }
  ],
  "all_scenarios_passed": false,
  "verdict_strings": [
    "PASS",
    "PASS",
    "PASS",
    "PASS",
    "PASS",
    "PASS",
    "PASS",
    "PASS",
    "FAIL"
  ]
}