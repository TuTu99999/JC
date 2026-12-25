Vectors generated from JC commit f2dafa8, releasepass.protocol.encode_descriptor and
releasepass.card_v3.descriptor. These wire sources match the copies in the integrated
backend pinned at bb107945. IDs, timestamps and content are synthetic.

Receipt signatures are deliberately fixed shape fixtures, not valid ECDSA signatures.
Tests cover binary encoding, semantic binding, uint64 and quota shape. Cryptographic
acceptance and real PC/SC/ADB operation require integration testing outside these tests.
