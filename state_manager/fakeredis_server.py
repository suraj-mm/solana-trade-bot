import fakeredis

# Global singleton so all state_manager modules share the same exact mock Redis server instance
shared_fake_server = fakeredis.FakeServer()
