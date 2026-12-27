Install and setup BitcoinLib
============================

Installation
------------

Install with pip
~~~~~~~~~~~~~~~~

.. code-block:: none

    $ pip install bitcoinlib

Package can be found at https://pypi.org/project/bitcoinlib/

Install from source
~~~~~~~~~~~~~~~~~~~

Required packages for Ubuntu, for other systems see below:

``apt install build-essential python3-dev pkg-config postgresql postgresql-contrib mariadb-server libpq-dev libmysqlclient-dev pkg-config``

Create a virtual environment for instance on linux with virtualenv:

.. code-block:: bash

    $ virtualenv -p ~/.virtualenvs/bitcoinlib
    $ source ~/.virtualenvs/bitcoinlib/bin/activate

Then clone the repository and install dependencies:

.. code-block:: bash

    $ git clone https://github.com/1200wd/bitcoinlib.git
    $ cd bitcoinlib
    $ python -m pip install .

You can test your local installation by running all unittests:

.. code-block:: bash

    $ python -m unittest


Package dependencies
~~~~~~~~~~~~~~~~~~~~

Required Python Packages, are automatically installed upon installing bitcoinlib:

* coincurve (Python bindings for libsecp256k1), on CPython through 3.13 for the platforms listed below
* ecdsa
* sqlalchemy
* requests
* pycryptodome

bitcoinlib installs coincurve by default on the following platforms with CPython through 3.13:

* Linux on x86-64, AArch64 and i686
* macOS on Intel and Apple silicon
* Windows on x86-64 and ARM64

On other platforms bitcoinlib installs with the pure Python ecdsa backend. You can install coincurve separately where
it is available. bitcoinlib logs a warning when it uses ecdsa. The ecdsa library is slower and does not protect against
side-channel attacks. Set the environment variable USE_COINCURVE to false to select ecdsa explicitly.


Other requirements Linux
~~~~~~~~~~~~~~~~~~~~~~~~

On Debian, Ubuntu or their derivatives:

``apt install build-essential python3-dev pkg-config postgresql postgresql-contrib mariadb-server libpq-dev libmysqlclient-dev pkg-config``

On Fedora, CentOS or RHEL:

``dnf install python3-devel``

On Alpine Linux, lightweight Linux used for Docker images:

``apk add python3-dev py3-pip gcc musl-dev libpq-dev postgresql postgresql-contrib mariadb-dev mysql-client``

On Kali linux:

``apt install postgresql postgresql-contrib libpq-dev pkg-config default-libmysqlclient-dev default-mysql-server``


Development environment
~~~~~~~~~~~~~~~~~~~~~~~

Install database packages for MySQL and PostgreSQL

``apt install mysql-server postgresql postgresql-contrib libmysqlclient-dev pkg-config libpq-dev``

Check for the latest version of the PostgreSQL dev server:

``apt install postgresql-server-dev-<version>``

From library root directory install the Python requirements

``python -m pip install .[dev]``

Then run the unittests to see if everything works

``python -m unittest``


Run without database
~~~~~~~~~~~~~~~~~~~~

If you do need the Wallet, Service or bitcoinlib tools you can use the library without database. Remove the
sqlalchemy module from the requirements or uninstall it with:

``python -m pip uninstall sqlalchemy``

When you uninstall the sqlalchemy database not all unittests will run, you need to run them separately. For instance
to run the test_keys unittest:

``python -m pip unittest tests/test_keys.py``


Other requirements Windows
~~~~~~~~~~~~~~~~~~~~~~~~~~

This library requires a Microsoft Visual C++ Compiler. For python version 3.5+ you will need Visual C++ 14.0.
Install Microsoft Visual Studio and include the "Microsoft Visual C++ Build Tools" which can be downloaded from
https://visualstudio.microsoft.com/downloads. Also see https://wiki.python.org/moin/WindowsCompilers

See Package dependencies above for the Python versions and Windows architectures that use coincurve by default.

When using Python on Windows it needs to be set to UTF-8 mode. You can do this by adding the PYTHONUTF8=1 to the
environment variables or use the -X utf8 command line option. Please see
https://docs.python.org/3/using/windows.html#win-utf8-mode for more information.


Update Bitcoinlib
-----------------

Before you update make sure to backup your database! Also backup your settings files in ./bitcoinlib/config if you
have made any changes.

If you installed the library with pip upgrade with

.. code-block:: none

    $ pip install bitcoinlib --upgrade

Otherwise pull the git repository.

After an update it might be necessary to update the config files. The config files will be overwritten
with new versions if you delete the .bitcoinlib/install.log file.

.. code-block:: none

    $ rm .bitcoinlib/install.log


Troubleshooting
---------------

Please make sure you have the Python development and SSL development packages installed, see 'Other requirements'
above.

You can also use pycryptodome, pyscrypt or scrypt. pyscript is a pure Python scrypt password-based key
derivation library. It works but it is slow when using BIP38 password protected keys.

If you run into issues do not hesitate to contact us or file an issue at https://github.com/1200wd/bitcoinlib/issues


Change data directory
---------------------

The default location for Bitcoinlib settings and data is in the user's dot bitcoinlib directory.
For Linux this would be ~/.bitcoinlib.
You can change the location of data, settings and database by specifying the directory in the system
environment 'BCL_DATA_DIR' variable:

.. code-block:: python

    os.environ['BCL_DATA_DIR'] = '/var/www/blocksmurfer/.bitcoinlib'
    # or a second directory in user home
    os.environ['BCL_DATA_DIR'] = '~/.bitcoinlib2'



Service providers and local nodes
---------------------------------

You can `Add another service Provider <manuals.add-provider.html>`_ to this library by updating settings
and write a new service provider class.

To increase reliability, speed and privacy or if you use this library in a production environment it
is advised to run your own Bitcoin node in combination with a Blockbook or ElectrumX server.

More setup information:

* `Setup connection to Blockbook node <manuals.setup-blockbook.html>`_
* `Setup connection to ElectrumX node <manuals.setup-electrumx.html>`_
* `Setup connection to Bitcoin Core node <manuals.setup-bitcoind-connection.html>`_

Some service providers require an API key to function or allow additional requests.
You can add this key to the provider settings file in .bitcoinlib/providers.json
