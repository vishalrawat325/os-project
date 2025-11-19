class BankersAlgorithm:
    def __init__(self, resources, claims):
        self.available = resources[:]
        self.claims = claims

    def request(self, thread_id, request_vector):
        for i in range(len(self.available)):
            if request_vector[i] > self.available[i]:
                return False
        # TODO: Proper safety check for more realistic Banker's
        return True
