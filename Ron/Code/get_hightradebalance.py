import argparse
import csv
import sys

from local_functions import colorize

cur_balance = 0

def main():

    def wide_formatter(prog):
        """Build a help formatter with wide columns.

    Args:
        prog (str): The program name.

    Returns:
        argparse.RawDescriptionHelpFormatter: The configured formatter.
    """
        return argparse.RawDescriptionHelpFormatter(
            prog,
            width=110,
            max_help_position=46,
        )

    parser = argparse.ArgumentParser(
        description="List PnL based on search criteria",
        epilog="""\
Usage examples:
  get_hightradebalance.py -h
  trades_list.py [-b Starting Balance] [-d Max Drawdown] [-w Amount to Win] -i <.csv report file>
""",
        formatter_class=wide_formatter,
    )

    parser.add_argument(
        "-b",
        "--balance",
        metavar="",
        help="\tStarting Balance",
    )

    parser.add_argument(
        "-d",
        "--drawdown",
        action="store_true",
        help="Max Drawdown",
    )

    parser.add_argument(
        "-w",
        "--win",
        action="store_true",
        help="\tAmount to win combine",
    )

    parser.add_argument(
        "-i",
        "--infile",
        metavar="",
        help="CSV Report file to process",
    )
 
    args = parser.parse_args()
    balances = 0
    total_balance = 0
    num_balances = 0
    avg_balance = 0
    cur_balance = 0

    start_balance = int(args.balance) if args.balance else 50000
    drawdown = int(args.drawdown) if args.drawdown else 2500
    goal = args.win if args.win else 3000
    goal = start_balance + goal

    if not args.infile:
        print("Error: Please provide a CSV report file to process using the -i option.")
        sys.exit(1)
    try:    
     with open(args.infile, newline="", encoding="utf-8-sig") as file:
            rows = csv.reader(file)
            next(rows)  # Skip the column headings.
            balances =  [float(row[5].replace("$", "").replace(",", "")) for row in rows if row]
            total_balance = sum(balances)
            num_balances = len(balances)
            if num_balances:
                avg_balance = total_balance / num_balances
            else:
                avg_balance = 0
            cur_balance = balances[-1]
    except FileNotFoundError:
        print(f"Error: The file '{args.infile}' was not found.")
        sys.exit(1)
    except Exception as e:
        print(f"Error: An unexpected error occurred while processing the file '{args.infile}': {e}")
        sys.exit(1)

    #    highest_row = max(rows, key=lambda row: float(row[5]))
 
    max_drawdown = max(balances) - drawdown

    
    print(f'\nMax Drawdown is:\t\t${max_drawdown:,.2f}')
    drawdown_remains = cur_balance - max_drawdown
    print(f"Highest recorded balance:\t${max(balances):,.2f}\nLowest recorded balance:\t${min(balances):,.2f}")
    print(f"Total Balances:\t\t\t${total_balance:,.2f}\nAverage balance:\t\t${avg_balance:,.2f}\nNumber of balances:\t\t{num_balances}")
    print(f"Current Balance is:\t\t${cur_balance:,.2f}")
    print(f"Max Drawdown is\t\t\t${max_drawdown:,.2f}")
    print(f"Drawdown Remaining is\t\t${drawdown_remains:,.2f}")
    print(f"Remaining to pass challenge is\t${(int(goal-cur_balance)):,.2f}\n")

if __name__ == "__main__":
    main()