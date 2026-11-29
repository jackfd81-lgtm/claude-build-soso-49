# Build 44.9 — Installation and Startup

## Option 1: Directly Executable Zipapp (`build44_9.pyz`)
```sh
chmod +x build44_9.pyz
./build44_9.pyz verify
./build44_9.pyz demo --json
./build44_9.pyz init --json
./build44_9.pyz doctor --json
./build44_9.pyz interactive
```

## Option 2: Installable Python Wheel
```sh
python3 -m pip install --no-index --no-deps suit_and_brains-44.9.0-py3-none-any.whl
suit-brains verify
suit-brains status --json
```

## Option 3: Source Archive (`build44_9_production_package.zip`)
```sh
unzip build44_9_production_package.zip -d soso_build44_9
cd soso_build44_9
python3 -W error::ResourceWarning verify_build44_9.py
```
