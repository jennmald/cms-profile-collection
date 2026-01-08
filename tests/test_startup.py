import os
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
import pytest
import matplotlib

# This is needed to prevent matplotlib from trying to use the X server
matplotlib.use('Agg')


@pytest.fixture
def mock_all_ophyd_devices():
    """
    Mock EpicsSignalBase methods to prevent any EPICS connections.
    All signals return 0 for reads and do nothing for writes.
    """
    import ophyd
    from ophyd.areadetector.base import ADBase

    @classmethod
    def cls_noop(cls, *args, **kwargs):
        return
    
    def noop(self, *args, **kwargs):
        return
    
    def mock_get(self, *args, **kwargs):
        return 0
    
    def mock_subscribe(self, *args, **kwargs):
        return 0
    
    def mock_get_asyn_digraph(self):
        """Mock the area detector asyn port digraph for testing."""
        import networkx as nx
        G = nx.DiGraph()
        # Create mock ports for cameras 2, 3, 4
        port_dict = {
            "cam02": MagicMock(),
            "cam03": MagicMock(),
            "cam04": MagicMock(),
        }
        return G, port_dict
    
    def mock_validate_asyn_ports(self):
        """Mock validation - skip in test environment."""
        pass

    # Save originals
    originals = {
        'Device.wait_for_connection': ophyd.Device.wait_for_connection,
        'Device.connected': ophyd.Device.connected,
        'EpicsSignal.wait_for_connection': ophyd.signal.EpicsSignal.wait_for_connection,
        'EpicsSignalBase.wait_for_connection': ophyd.signal.EpicsSignalBase.wait_for_connection,
        'EpicsSignalBase.get': ophyd.signal.EpicsSignalBase.get,
        'EpicsSignalBase.put': ophyd.signal.EpicsSignalBase.put,
        'EpicsSignalBase.subscribe': ophyd.signal.EpicsSignalBase.subscribe,
        'EpicsSignalBase.set': ophyd.signal.EpicsSignalBase.set,
        'EpicsSignalBase.set_defaults': ophyd.signal.EpicsSignalBase.set_defaults,
        'PVPositioner.position': ophyd.PVPositioner.position,
        'EpicsMotor.position': ophyd.EpicsMotor.position,
        'ADBase.get_asyn_digraph': ADBase.get_asyn_digraph,
        'ADBase.validate_asyn_ports': ADBase.validate_asyn_ports,
    }

    # Apply mocks
    ophyd.Device.wait_for_connection = noop
    ophyd.Device.connected = property(lambda self: True)
    ophyd.signal.EpicsSignal.wait_for_connection = noop
    ophyd.signal.EpicsSignalBase.wait_for_connection = noop
    ophyd.signal.EpicsSignalBase.get = mock_get
    ophyd.signal.EpicsSignalBase.put = noop
    ophyd.signal.EpicsSignalBase.subscribe = mock_subscribe
    ophyd.signal.EpicsSignalBase.set = noop
    ophyd.signal.EpicsSignalBase.set_defaults = cls_noop
    
    # Mock position property to return a safe default for disconnected motors
    ophyd.PVPositioner.position = property(lambda self: 0.0)
    ophyd.EpicsMotor.position = property(lambda self: 0.0)
    
    # Mock area detector asyn digraph and validation
    ADBase.get_asyn_digraph = mock_get_asyn_digraph
    ADBase.validate_asyn_ports = mock_validate_asyn_ports
    
    yield
    
    # Restore originals
    ophyd.Device.wait_for_connection = originals['Device.wait_for_connection']
    ophyd.Device.connected = originals['Device.connected']
    ophyd.signal.EpicsSignal.wait_for_connection = originals['EpicsSignal.wait_for_connection']
    ophyd.signal.EpicsSignalBase.wait_for_connection = originals['EpicsSignalBase.wait_for_connection']
    ophyd.signal.EpicsSignalBase.get = originals['EpicsSignalBase.get']
    ophyd.signal.EpicsSignalBase.put = originals['EpicsSignalBase.put']
    ophyd.signal.EpicsSignalBase.subscribe = originals['EpicsSignalBase.subscribe']
    ophyd.signal.EpicsSignalBase.set = originals['EpicsSignalBase.set']
    ophyd.signal.EpicsSignalBase.set_defaults = originals['EpicsSignalBase.set_defaults']
    ophyd.PVPositioner.position = originals['PVPositioner.position']
    ophyd.EpicsMotor.position = originals['EpicsMotor.position']
    ADBase.get_asyn_digraph = originals['ADBase.get_asyn_digraph']
    ADBase.validate_asyn_ports = originals['ADBase.validate_asyn_ports']


@pytest.fixture
def mock_services():
    with patch("redis.Redis", return_value=MagicMock()), \
         patch("tiled.client.from_profile", return_value=MagicMock()), \
         patch("tiled.client.from_uri", return_value=MagicMock()), \
         patch("pyOlog.SimpleOlogClient", return_value=MagicMock()):
        os.environ["TILED_BLUESKY_WRITING_API_KEY_CMS"] = "mocked_api_key"
        yield
    del os.environ["TILED_BLUESKY_WRITING_API_KEY_CMS"]

@pytest.fixture
def mock_nslsii():
    def mock_configure_base(ipython_user_ns, beamline_name=None, **kwargs):
        from bluesky.callbacks.best_effort import BestEffortCallback
        ipython_user_ns["RE"] = MagicMock()
        ipython_user_ns["sd"] = MagicMock()
        ipython_user_ns["db"] = MagicMock()
        ipython_user_ns["bec"] = BestEffortCallback()
        

    def mock_configure_kafka_publisher(run_engine, beamline_name=None, **kwargs):
        ...

    with patch("nslsii.configure_base", side_effect=mock_configure_base), \
         patch("nslsii.configure_kafka_publisher", side_effect=mock_configure_kafka_publisher):
        yield


@pytest.fixture
def startup_dir():
    profile_dir = Path(__file__).parent.parent
    startup_dir = profile_dir / "startup"
    sys.path.insert(0, str(startup_dir))
    yield startup_dir
    sys.path.remove(str(startup_dir))


@pytest.fixture
def startup_shell(mock_all_ophyd_devices, mock_services, mock_nslsii, startup_dir):
    from IPython.core.interactiveshell import InteractiveShell
    from IPython.core.profiledir import ProfileDir
    import pandas as pd
    import io
    
    # Use the project directory as the profile directory (like --profile-dir=.)
    project_dir = startup_dir.parent
    profile_dir = ProfileDir(location=str(project_dir))
    
    shell = InteractiveShell.instance(profile_dir=profile_dir)
    
    # Create a mock CMS config CSV data (with index column)
    mock_cms_config = """,bsx_pos,_delta_y_hover,_delta_y_slot,_delta_garage_x,_delta_garage_y,_position_safe,_position_sample_gripped,_position_hold,_position_garage,_position_stg_exchange,_position_stg_safe,time
0,0.0,0.0,0.0,0.0,0.0,"[0.0, 0.0, 0.0, 0.0, 0.0]","[0.0, 0.0, 0.0, 0.0, 0.0]","[0.0, 0.0, 0.0, 0.0, 0.0]","[0.0, 0.0, 0.0, 0.0, 0.0]","[0.0, 0.0, 0.0, 0.0, 0.0]","[0.0, 0.0, 0.0, 0.0, 0.0]",Mock Time"""
    
    original_read_csv = pd.read_csv
    
    def mock_read_csv(filepath_or_buffer, *args, **kwargs):
        # If it's the cms_config file, return mock data
        if isinstance(filepath_or_buffer, str) and '.cms_config' in filepath_or_buffer:
            return original_read_csv(io.StringIO(mock_cms_config), *args, **kwargs)
        return original_read_csv(filepath_or_buffer, *args, **kwargs)
    
    try:
        with patch("builtins.input", return_value="CMS"), \
             patch("pandas.read_csv", side_effect=mock_read_csv):
            for file in sorted(startup_dir.glob("*.py")):
                print(f"Running {file}")
                shell.user_ns['__file__'] = str(file)
                with open(file, "r") as f:
                    code = f.read()
                result = shell.run_cell(code, store_history=True, silent=True)
                result.raise_error()
            globals().update(shell.user_ns)
            yield shell
    finally:
        InteractiveShell.clear_instance()


def test_startup_namespace(startup_shell):
    assert "RE" in globals(), "RunEngine not found"
    assert "bec" in globals(), "BestEffortCallback not found"