
import yfinance as yf


# def calc_price_diff(stock:yfinance.ticker.Ticker) -> tuple(str, str):
#     """
#     Placeholder to calculate total loss/gain 
#     """

class StockAnalyzer():

    def get_sectors_percent(self, stock_list: list[str]) -> list[dict[str,float]]:
        """
        Analyzes a listed of stocks sector's and return their percentages:

        Args:
            stock_list: List of str stock tickers
        
        Returns:
            list of [dictionaries{sector: %}]
        """

        sector_list = []
        sector_tally ={}
        for stock in stock_list:
            sec = yf.Ticker(stock).info.get("sector")
            sector_list.append(sec)
            sector_tally[sec] = sector_tally.get(sec, 0) + 1

        total_count = sum(sector_tally.values())

        sec_percent_list = []
        for key, val in sector_tally.items():
            sec_percent_list.append({key: ( (val/total_count) * 100 )})


        return sec_percent_list




# Example of how to use get_sectors_percent()
# stock_list = ["NVDA", "AAPL", "CHWY", "DVN", "CLF", "AMD"]
# sa = StockAnalyzers()
# sector_list = sa.get_sectors_percent(stock_list)
# print(sector_list)