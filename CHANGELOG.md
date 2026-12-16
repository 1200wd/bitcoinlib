# RELEASE 0.8.0 - UNRELEASED

Correction: a previous version of these release notes listed #549 as included in 0.7.11. 
It was not included in this release and will ship in the next version.

- **Hardened derivation from a public key raises an error instead of deriving a
  non-standard path.** A wallet created from a master xpub labeled its keys
  `m/44'/0'/0'/0/0` but silently derived `m/44/0/0/0/0`. Watch-only wallets
  should be created from the account-level xpub (`key.public_master()`). (#549)


# RELEASE 0.7.11 - Security / fund-safety fixes

**PLEASE NOTE: This release contains security and fund-safety fixes. 
Please update to this version as soon as possible. Read below for details.**

## Security

- **Saved transactions no longer contain private key material.**
  `Transaction.save()` and `WalletTransaction.save()` serialized input keys and
  signature secrets (private key and nonce). Saving now strips private
  information via the new `Transaction.public()`. Exported transactions 
  with earlier versions may contain key material; recreate them, and rotate 
  keys whose transactions were exported and shared.
- **BIP38 encryption: default randomness was reused within a process.** The
  `owner_salt` and `seed` arguments of `bip38_intermediate_password` and
  `bip38_create_new_encrypted_wif` were drawn once at import time, so multiple
  keys created in the same session shared the same seed. Salt and seed are now
  drawn fresh on each call. If you generated multiple BIP38 keys in a single
  process with earlier versions, regenerate them. (#506)
- **Checksums are validated independently of `python -O`.** Base58 checksum
  checks in `addr_base58_to_pubkeyhash` and `bip38_create_new_encrypted_wif`
  used `assert`, which compiled away under optimized Python. They now raise
  `EncodingError` in all modes.
- **Invalid extended keys are rejected.** `HDKey` no longer accepts xpub/xprv
  strings with a failed checksum (silent acceptance previously led to wallets
  watching addresses of mistyped keys). Importing invalid vectors from BIP32
  test vector 5 now raises.


## Fixes

- **BIP143 signature hash: SIGHASH_NONE and SIGHASH_SINGLE were swapped** for
  segwit inputs, producing wrong commitments for both types. Fixed and pinned
  against the BIP143 test vectors. (#524)
- **BIP38 intermediate passphrases accept `sequence=0`**, the first value of
  the documented 0–4095 range, previously rejected by a falsiness check. (#507)
- **Mnemonic word count fixed** for `to_mnemonic(add_checksum=False)`:
  non-checksum phrases of 16 bytes produced the wrong number of words.
  Word count is now exact ceiling division of entropy bits by 11. (#541)
- **`Transaction.raw()` / block parsing reject non-canonical and truncated
  CompactSize integers** (matching Bitcoin Core), fixing a parser offset bug
  for truncated varints. Scripts of exactly 65535 bytes round-trip correctly.
  (#513, #516)
- **Legacy signing supports SIGHASH_NONE, SIGHASH_SINGLE and ANYONECANPAY.**
  `Transaction.sign()` now accepts the six standard hash types, stores them per
  input, and computes legacy signature hashes per Bitcoin Core's rules,
  validated against Core's `sighash.json` vectors (legacy hash coverage: 280/500
  passing; remaining gaps — `OP_CODESEPARATOR` handling — tracked separately).
  Fixes #402. Out-of-range SIGHASH_SINGLE is refused at signing and preserved
  for verification (the number-1 consensus digest). (#529)
- Fixes for the Value class
- Correct Script.parse data length for bytes and hex
- Fixes and updates for the ElectrumX provider

## Changes

- **Cosigner order no longer re-sorted at wallet creation.** Keys of a multisig
  wallet keep the order you provide; addresses remain identical for all
  participants because multisig scripts sort public keys at script level per
  BIP67. The `sort_keys` parameter now controls script-level BIP67 sorting
  only. Wallets created with earlier versions derive unchanged addresses.
- Add SoChain provider for API v3
- Added a security police, see the [security policy](SECURITY.md) for details.


Thanks to @devdavidejesus and @fametrano for the important security fixes!  
And many thanks to @doersf for the SoChain provider update, 
@wavebyrd for the Value fixes, @takinanton for fixes in Mnemonic and scripts and 
@Ranjeet Gujjar.


RELEASE 0.7.10 - Improve Blockbook, Electrum and Trezor multisig integration
============================================================================
* Improved Blockbook integration
* Improve Electrum and Trezor multisig wallet integration
* Simplified provider configuration
* Allow different key paths in multisig wallets
* Correctly sort key paths in multisig wallets
* Fix various multisig wallet issues
* Fully implement BIP67 key sorting
* Fix BIP38 encryption issues

RELEASE 0.7.9 - Improve wallet transaction scanning
===================================================
* Fix and improve ElectrumX client
* Fix WalletKey errors when scanning
* Ignore dust transactions in utxo_last
* Improve unit-testing, update Github Actions
* Fix various provider issues
* Improved scanning for unconfirmed transactions

RELEASE 0.7.8 - Improve encoding, allow to use database-less
============================================================
* Write own DER signatures encoding and decoding methods
* Write own Dirichlet distribution method, avoid use of numpy
* Avoid use of DbKey in Wallet class
* Allow to run Bitcoinlib without sqlalchemy database
* Correct grammar, typos in docstrings
* Ignore dust outputs in Wallet class
* Test with Python 3.13 and 3.14
* Avoid unittest failures on Coveralls outage

RELEASE 0.7.7 - MariaDb support, fix database issues
====================================================
* Add and test support for MariaDb
* Fix database issues
* Avoid returning database objects
* Update docstrings
* Fix various provider issues

RELEASE 0.7.6 - Message signing and deterministic signatures
============================================================
* Add signing and verifying of Bitcoin messages
* Improve UTXO selection
* Implement RFC6979 deterministic signature algorithm
* Improve Signature class
* Support deterministic signatures for Windows
* Add message signing methods to Wallet class
* Various provider updates

RELEASE 0.7.5 - Add Nownodes provider, code cleanup, various bugfixes
=====================================================================
* Add Nownodes provider
* Fix mixup private and public key in get_key_format
* Use string interpolation
* Cleanup code, remove deprecated methods
* Provider updates for litecoin legacy network
* Various other bugfixes

RELEASE 0.7.4 - Add and updates providers, improve blockchain parsing
=====================================================================
* Add testnet4, signet Blockbook provider
* Allow to manage unrecognised keys and transactions for blockchain parsing
* Fix issue with uncompressed wallet keys
* Fix Blocksmurfer provider issues
* Various provider updates and fixes
* Update FAQ page and documentation
* Avoid litecoin unittest issues

RELEASE 0.7.3 - Fix provider issues, increase performance
=========================================================
* ElectrumX and Blockbook examples and documentation
* Add mempool Signet provider
* Fix documentation build
* Enable unittest for Bitaps
* Fix Mempool provider transaction order
* Fix incorrect txid's when parsing blocks
* Fix other provider issues
* Improve provider performance

RELEASE 0.7.2 - ElectrumX, Signet, Blocksmurfer API
===================================================
* ElectrumX server support
* Bitcoin Signet support
* Use API keys for Blocksmurfer
* Portuguese mnemonic wordlist
* Fix issue with taproot transactions

RELEASE 0.7.1 - Blockbook, Testnet4 and improve Service class
=============================================================
* Improve Blockbook integration
* Update manuals and review documentation
* Measure execution time in Service class
* Add support for Bitcoin testnet4
* Allow to use single provider or disable provider in Service
* Improve configuration: specify directory instead of config file
* Disable mempool provider due to API issues

RELEASE 0.7.0 - Add bumpfee, bitcoin core connection and many more
==================================================================
* Improve connections with bitcoin core wallet
* Support multiple bitcoin core wallets
* Allow to bump transaction fee
* Allow to remove old unconfirmed transactions from wallet
* Use segwit as default for all classes
* Add debugger to Script class
* Improve Script class
* Cleanup Input class and improve speed
* Improve fee estimates
* Fix various provider issues
* Fix MySQL en PostgreSQL issues and unittesting
* Fix p2pk script issues
* Fix issues with redeemscripts
* Rename Transaction.offline to Transaction.broadcast
* Allow to disable random transaction output order
* Use timezone UTC for all dates
* Fix SQLAlchemy session and database issues
* Check and update examples and documentation
* Add Litecoinspace mempool provider
* Add support for Python 3.12

RELEASE 0.6.15 - Small bugfixes, documentation updates
======================================================
* Some small bugfixes
* New properties for WalletKey class for multisig wallets
* Add Bcoin documentation, add FAQ, update other documentation
* Add dockerfile for Linux Mint

RELEASE 0.6.14 - Update installation instruction, docker & bugfixes
===================================================================
* Update installation instructions
* Add Docker files for testing and installation testing
* Fix Bitcoind constructors
* Fix issue with hexadecimal passwords for Mnemonics
* Fix regtest address prefix

RELEASE 0.6.13 - Update config & fix some bugs
==============================================
* Rewrite configuration files for easier installation
* Fix issues with bitcoind and litecoind client
* Fix encoding issues with Python3.11 and Windows

RELEASE 0.6.12 - Prepare for Taproot
====================================
* Parse p2tr input scripts
* Fix issues with coinbase segwit transactions
* Ignore extra signatures when creating unlocking script
* Clarify wording of amount parameter in clw
* Add parsing taproot transactions unittests

RELEASE 0.6.11 - Bugfix release
===============================
* Fix issues with mempool.space, bcoin, litecoind and bitcoind
* Fix data type mixup in Service.getblock
* Fix installation issues with old Python versions
* Fix p2tr addresses with non-standard witness version

RELEASE 0.6.10 - Field and database encryption
==============================================
* Allow to encrypt private key fields in database
* Include examples/documentation for field and full database encryption
* Fixed various provider issues
* Fixed unittests fee issues
* Fixed secure bitcoind connection

RELEASE 0.6.9 - Bugfixes and service provider update
====================================================
* Remove Chainso provider
* Add Blockbook providers
* Fix litecoinblockexplorer, bitaps provider
* Other bugfixes and unittest issues

RELEASE 0.6.7 - Fix installation, dependencies and provider issues
==================================================================
* Fix installation issues
* Use pycryptodome for Ripemd160, scrypt and AES
* Fix Litecoin issues
* Add support for p2tr addresses
* Fix support for Blocksmurfer provider
* Fix many service provider issues

RELEASE 0.6.6 - Service provider updates
========================================
* Add new methods to bitcoind provider
* Allow to parse and send to bech32m addresses
* Limit/offset on transactions query
* Cache blockcount and increase efficiency
* Fix and update various service providers
* Cache more utxo's to reduce requests

RELEASE 0.6.5 - Improve speed and fix installation issues
=========================================================
* Improve speed of Key object
* Parse block transactions as dict
* Improve and speedup unittesting
* Speedup large wallet deletion
* Allow use of pycryptodome wallet and make scrypt library optional
* Fix unidecode error in Network

RELEASE 0.6.4 - Blockchain parsing and bugfixes
===============================================
* Allow to parse blocks with unrecognised transactions
* Improve block and transaction parsing speed
* Improve fee estimates and transaction size calculation
* Fix coveralls
* Various bugfixes and provider issues

RELEASE 0.6.3 - Mempool, Github actions, bugfixes
=================================================
* Add mempool.space provider
* Move unittesting to workflow in Github Actions
* Add support for bech32m addresses
* Test regtest and update providers
* Various bugfixes

RELEASE 0.6.2 - Bugfixes October 2021
=====================================
* Fix logging issues
* Add Bitflyer client
* Remove Coinfees client
* Fix various provider and service request issues

RELEASE 0.6.1 - Minor bug fixes
===============================
* Issues with bcoin, litcoind, bitcoind provider
* Use correct Bitcoin symbol
* Typos and other small bugfixes

RELEASE 0.6.0 - Scripts
=======================
* Add Script class to parse, create and validate scripts
* Add Stack class and methods for script language
* Use Script class in Transaction, Input, Output, Block and Wallet
* Remove old service providers and fix provider various issues
* Use standardised method names: hex, parse, parse_hex, etc in all classes

RELEASE 0.5.3 - Bugfixes March 2021
===================================
* Issues with unconfirmed transactions
* Delete wallet transactions
* Fix key balance update issues
* Fix various issues
* Add unittests

RELEASE 0.5.2 - Privacy & Security
==================================
* Locktime updates
* BIP38 updates
* Random change outputs
* Random input / output order
* SQLCipher support
* Avoid dust utxos

RELEASE 0.5.1 - New Value class
===============================
* Added new Value class to represent cryptocurrency values
* Accept Value class in Wallet and Transaction methods
* Fix some service, database and cache issues

RELEASE 0.5.0 - Refactor database and cache
===========================================
* Increase cache database efficiency and reduce storage size
* Refactor wallet and transaction database
* Remove Python 2 support
* Remove deprecated methods
* Shorter class names: Wallet, WalletTransaction, WalletKey
* Add method to retrieve input values for transactions
* Fix various bugs in Service, Wallet, Mnemonic and Transaction classes

PLEASE NOTE: It is not possible to update database from version <0.4.x to 0.5.0.
You need the updatedb.py script to copy masterkeys and recreate wallets and transactions.

RELEASE 0.4.19 - Bug fix and cache updates
==========================================
* Fix errors in Blockstream and Litecoinblockexplorer
* Increase cache efficiency

RELEASE 0.4.17 - Bug fix release
================================
* Fix logging, cache and database issues
* Fix several bitcoind noode issues
* Fix issues with Block object
* Fix issues with Chainso, Blocksmurfer, Blockcypher and Blockchair
* Disable cache when database problems occur
* Add Quantity class to represent very large/small numbers

RELEASE 0.4.16 - Blocks
=======================
* Create Block object to parse, serialize and extract information
* Add getblock and getblock method to service providers
* Add caching for blocks
* Fix various issues with service providers
* Fix conversion issues, and increase speed by avoiding unnecessary conversions
* Add Dogecoin

RELEASE 0.4.15 - Integrate Blocksmurfer
=======================================
* Add support for new bitcoinlib-based Blocksmurfer provider
* Fix issues with Service class and service providers
* Fix various Bcoin issues
* Fix antique P2PK transactions
* Improve database and caching performance
* Fix issues with incorrect balance, number of txs or utoxs in cache
* Add spending transaction information in transaction outputs
* Add getblock method

RELEASE 0.4.14 - Refactor logging
=================================
* Simplify logging and configuration
* Use pathlib module instead of os.path
* Allow to use mysql or postgresql for cache database
* Fix some issues from service providers

RELEASE 0.4.13 - Add caching
============================
* Cache transactions and address info retrieved from Service providers
* Increase efficiency when updating transactions
* Fix path issues in Windows
* Disable Python 3.4 support, add 3.8 tests
* Fix several transaction update issues

RELEASE 0.4.12 - Documentation and install update
=================================================
* Enable database backup
* Fix documentation build
* Review all documentation
* Add Jupyter manual
* Add various unittests
* Fix issues with service providers
* Fix many minor bugs

RELEASE 0.4.11 - Provider update
================================
* Add support for bcoin client
* Add support for mysql and postgresql databases
* Add blockstream, bitaps and smartbit provider
* Improve scan and update transaction methods
* Remove obsolete providers
* Fix bitcoind and litecoind issues
* Fix various provider issues

RELEASE 0.4.9, 0.4.10 - Fix install
===================================
* Fix pip install on some platforms

RELEASE 0.4.8 - Use coverage, improve testing and fix issues
============================================================
* Add many unittests and increase coverage > 90%
* Update documentation, docstrings
* Rewrite HDWalletTransaction classes
* Improve bitcoind Service client
* Partially remove blockexplorer support and unittests
* Improve database update scripts, add version numbering

RELEASE 0.4.7 - ECDSA updates and minor fixes
=============================================
* Improve and speed up use of ECDSA cryptography methods
* No private keys in json and dict outputs by default
* Bugfixes, PEP8 fixes and docstring updates

RELEASE 0.4.6 - Use fastecdsa library
=====================================
* Use fastecda library instead of ecdsa
* Still support ecdsa library as fallback and for Windows
* Use RFC6979 deterministic signatures (from fastecdsa)
* Add support and Travis CI tests for Windows OS
* Add new Signature class to manage and create signatures
* Fix some private key generation issues and add extra tests

RELEASE 0.4.5 - Rewrite Wallet, Key and Transaction Classes
===========================================================
* Add support for accounts in Segwit wallets
* Add segwit key import
* Add support for address only wallets
* Fix and update use of key paths in wallets
* Use a single method for creating wallets, mark create_multisig() as obsolete
* Return and use public keys by default
* Add dunder methods, as_dict() and as_json to main classes
* Use Address class in other classes
* Fix issues with key_depths and paths in wallets
* Update network definitions, add segwit WIFs
* Rename account_key and account_multisig_key methods to public_master()
* Performance improvements in encoding
* Many other code cleanups and bug fixes

RELEASE 0.4.4 - Fix utxo and provider issues, add pyscrypt support
==================================================================
* Fix various issues with updating UTXO's
* Add pyscrypt support thanks to @x-falcon
* Fix issues with BlockExplorer and Blockr
* Allow to sign tx with HDKey
* Allow to change wallet key names

RELEASE 0.4.3 - More Segwit fixes
=================================
* Fix various segwit issues, add unittests and update docstrings

RELEASE 0.4.2 - Segwit update
=============================
* Fix issues with Blockchair, BlockExplorer and CryptoID provider
* Calculate vsize, virtual size for segwit transactions
* Add support for SegWit to CLI wallet
* Allow use of user defined key paths
* Support and use BIP45, BIP48, BIP49 and BIP84 key paths
* Allow to import ypub/yprv/zpub/zprv keys
* Fixed fee and transaction size estimation issues
* Fixed litecoind issues thanks to @slush0

RELEASE 0.4.0 - Segwit release
==============================
* Added segwit support
* Added support for Python 3.7
* Add support for Blockchair provider
* Add CLTV and CSV timelock support